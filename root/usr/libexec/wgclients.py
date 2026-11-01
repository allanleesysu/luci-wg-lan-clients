#!/usr/bin/python3
"""WG LAN mirrors v1. No interface, route, DHCP, or uplink changes."""
import fcntl, hashlib, ipaddress as ip, json, os, re, shlex, subprocess, sys, tempfile, time
from pathlib import Path

CHAINS = ("wgclients_dnat", "wgclients_snat", "wgclients_forward")
STATE = Path("/var/run/wgclients-state.json")
HISTORY = Path("/etc/wgclients-history.json")
MAC = re.compile(r"^[0-9a-f]{2}(?::[0-9a-f]{2}){5}$")
ID = re.compile(r"^[a-z][a-z0-9_]{0,15}$")
DEV = re.compile(r"^[A-Za-z0-9_.-]{1,15}$")

def run(args, data=None, required=True, timeout=8):
    p = subprocess.run(args, input=data, text=True, capture_output=True, timeout=timeout)
    if required and p.returncode:
        raise ValueError((p.stderr or p.stdout or "Command failed").strip()[:600])
    return p

def jrun(args):
    return json.loads(run(args).stdout)

def atomic(path, data, mode=0o600):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=path.name+".", dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def config(name):
    p = run(["uci", "-q", "export", name], required=False)
    if p.returncode:
        return []
    sections, current = [], None
    for line in p.stdout.splitlines():
        f = shlex.split(line, comments=True)
        if not f:
            continue
        if f[0] == "config":
            current = {"type": f[1], "id": f[2] if len(f)>2 else ""}
            sections.append(current)
        elif current is not None and len(f) == 3 and f[0] == "option":
            current[f[1]] = f[2]
        elif current is not None and len(f) == 3 and f[0] == "list":
            current.setdefault(f[1], []).append(f[2])
    return sections

def values(x):
    return x if isinstance(x, list) else str(x or "").split()

def readjson(path, fallback):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return fallback

def topo(interface="lan"):
    if not DEV.fullmatch(interface):
        raise ValueError("Invalid LAN interface")
    s = jrun(["ubus", "call", "network.interface."+interface, "status"])
    if not s.get("up") or not s.get("ipv4-address"):
        raise ValueError("LAN is not up with an IPv4 address")
    a = s["ipv4-address"][0]
    net = ip.ip_network(f'{a["address"]}/{a["mask"]}', strict=False)
    if net.version != 4 or net.prefixlen > 24:
        raise ValueError("LAN must contain at least one /24")
    dev = s["l3_device"]
    if not DEV.fullmatch(dev):
        raise ValueError("Invalid LAN device")
    return {"interface":interface,"device":dev, "address":a["address"], "network":str(net),
            "first24":str(ip.ip_network(f"{net.network_address}/24"))}

def normalized_profile(s):
    name = s.get("id", "")
    if not ID.fullmatch(name):
        raise ValueError("Network ID must start with a letter; use up to 16 lowercase letters, digits or underscores")
    interface = s.get("interface", "")
    if not DEV.fullmatch(interface):
        raise ValueError("Invalid WG interface name")
    site = ip.ip_network(s.get("site_prefix", ""), strict=True)
    if site.version != 4 or site.prefixlen != 24:
        raise ValueError("Each WG site allocation must be an IPv4 /24")
    remote = [ip.ip_network(x, strict=True) for x in values(s.get("remote_prefixes"))]
    if not 1 <= len(remote) <= 8 or any(n.version != 4 or n.prefixlen < 8 for n in remote):
        raise ValueError("Specify 1–8 remote IPv4 prefixes, /8 or narrower; default routes are not accepted")
    if not any(site.subnet_of(n) for n in remote):
        raise ValueError("Remote WG ranges must include the WG site /24")
    return {"id":name, "label":str(s.get("label") or name)[:64], "interface":interface,
            "site_prefix":str(site), "remote_prefixes":[str(n) for n in remote],
            "enabled":s.get("enabled", "1") in ("1", True, 1)}

def profile_errors(profiles, t, check_live=True):
    errors = {}
    devices = set(run(["wg", "show", "interfaces"]).stdout.split()) if check_live else set()
    for p in profiles:
        e = []
        if ip.ip_network(p["site_prefix"]).overlaps(ip.ip_network(t["network"])):
            e.append("WG site allocation overlaps the LAN")
        if check_live:
            if p["interface"] not in devices:
                e.append("Interface is not an active WireGuard interface")
            else:
                x = run(["ip", "-j", "-4", "addr", "show", "dev", p["interface"]])
                addrs = [a["local"] for d in json.loads(x.stdout) for a in d.get("addr_info", [])]
                site = ip.ip_network(p["site_prefix"])
                if not any(ip.ip_address(a) in site for a in addrs):
                    e.append("WG interface has no address in this site allocation")
        errors[p["id"]] = e
    for i, a in enumerate(profiles):
        for b in profiles[i+1:]:
            if ip.ip_network(a["site_prefix"]).overlaps(ip.ip_network(b["site_prefix"])):
                errors[a["id"]].append("WG site allocation overlaps another configured network")
                errors[b["id"]].append("WG site allocation overlaps another configured network")
            if a["interface"] == b["interface"] and any(
                ip.ip_network(x).overlaps(ip.ip_network(y))
                for x in a["remote_prefixes"] for y in b["remote_prefixes"]):
                errors[a["id"]].append("Remote ranges overlap another network on the same interface")
                errors[b["id"]].append("Remote ranges overlap another network on the same interface")
    return errors

def inventory(sections, t, leases=None, neighbors=None, configured=()):
    clients, counts = {}, {}
    for s in sections:
        if s.get("type") != "host":
            continue
        macs = [str(m).lower() for m in values(s.get("mac"))]
        for m in macs:
            if not MAC.fullmatch(m):
                continue
            counts[m] = counts.get(m, 0) + 1
            clients[m] = {"mac":m, "name":s.get("name", ""), "ipv4":str(s.get("ip", "")),
                          "registered":True, "single_mac":len(macs)==1, "lease_ipv4":"",
                          "reservation_enabled":s.get("enable","1")!="0"}
    for line in (leases or "").splitlines():
        f = line.split()
        if len(f)<4 or not MAC.fullmatch(f[1].lower()):
            continue
        m = f[1].lower()
        c = clients.setdefault(m, {"mac":m,"name":"","ipv4":f[2],"registered":False,"single_mac":True})
        c["lease_ipv4"] = f[2]
        if not c["name"] and f[3] != "*":
            c["name"] = f[3]
    for n in (neighbors or []):
        m=str(n.get("lladdr","")).lower()
        try:
            address=ip.ip_address(n.get("dst",""))
        except ValueError:
            continue
        if MAC.fullmatch(m) and address in ip.ip_network(t["network"]):
            clients.setdefault(m,{"mac":m,"name":"","ipv4":str(address),"registered":False,"single_mac":True})
    for m in configured:
        clients.setdefault(m, {"mac":m,"name":"","ipv4":"","registered":False,"single_mac":True})
    ipcounts = {}
    for c in clients.values():
        if c["registered"]:
            ipcounts[c["ipv4"]] = ipcounts.get(c["ipv4"],0)+1
    byip = {n["dst"]:str(n.get("lladdr","")).lower() for n in (neighbors or []) if n.get("lladdr")}
    first = ip.ip_network(t["first24"])
    for c in clients.values():
        reason = ""
        addr = None
        try:
            addr = ip.ip_address(c["ipv4"])
        except ValueError:
            pass
        if not c["registered"]:
            reason = "Create a static DHCP reservation first"
        elif not c.get("reservation_enabled",True):
            reason = "DHCP reservation is disabled"
        elif not c["single_mac"] or counts.get(c["mac"],0) != 1 or ipcounts.get(c["ipv4"],0) != 1:
            reason = "Reservation must have a unique IPv4 address and one unique MAC"
        elif not isinstance(addr, ip.IPv4Address) or addr not in first:
            reason = "Reserved IPv4 must be in the first LAN /24: "+str(first)
        elif int(str(addr).split(".")[-1]) not in range(2,255) or str(addr)==t["address"]:
            reason = "Host suffix must be .2–.254 and cannot be the router address"
        elif int(c["mac"][:2],16)&1:
            reason = "Reservation must use a unicast MAC address"
        elif byip.get(c["ipv4"]) and byip[c["ipv4"]] != c["mac"]:
            reason = "Current LAN neighbor at this IPv4 has a different MAC"
        elif c.get("lease_ipv4") and c["lease_ipv4"] != c["ipv4"]:
            reason = "Client lease does not yet match its reservation"
        c["eligible"] = not reason
        c["reason"] = reason
        c["observed"] = byip.get(c["ipv4"]) == c["mac"]
        c.pop("single_mac",None)
    return sorted(clients.values(),key=lambda c:(not c["registered"], c["name"].lower(),c["mac"]))

def snapshot(check_live=True):
    settings=config("wgclients")
    profiles=[normalized_profile(s) for s in settings if s["type"]=="network"]
    globals_=next((s for s in settings if s["type"]=="globals"),{})
    source=globals_.get("reservation_source","local")
    if source=="upstream":source="manual"
    if source not in ("local","manual"):raise ValueError("Invalid mode")
    default_lan=globals_.get("lan_interface","lan")
    choices={}
    dump=jrun(["ubus","call","network.interface","dump"])
    for s in dump.get("interface",[]):
        name=s.get("interface","")
        if s.get("up") and s.get("proto") in ("static","dhcp") and s.get("ipv4-address") and s.get("l3_device")!="lo":
            try:choices[name]=topo(name)
            except (ValueError,subprocess.TimeoutExpired):pass
    if default_lan not in choices and source=="local":
        raise ValueError("Managed DHCP LAN is down or has no IPv4 /24")
    if not choices:raise ValueError("No usable LAN interface is up")
    t=choices.get(default_lan) or next(iter(choices.values()))
    errors=profile_errors(profiles,t,check_live)
    reservations=[s for s in settings if s["type"] in ("binding","reservation")]
    configured_lans={default_lan}
    if source=="manual":
        configured_lans.update(s.get("lan_interface",default_lan) for s in reservations)
        configured_lans.update(s.get("lan_interface",default_lan) for s in settings if s["type"]=="client")
    contexts={}
    context_errors={}
    for name in configured_lans:
        if name in choices:
            contexts[name]=choices[name]
        else:
            context_errors[name]="Bound LAN interface is down or has no usable IPv4 /24"
    enabled={(s.get("network"),s.get("lan_interface",default_lan),str(s.get("mac","")).lower())
             for s in settings if s["type"]=="client" and s.get("enabled")=="1"}
    try:leases=Path("/tmp/dhcp.leases").read_text()
    except OSError:leases=""
    clients=[]
    for name,context in contexts.items():
        sections=config("dhcp") if source=="local" else [
            dict(s,type="host",ip=s.get("ipv4",""),enable="1") for s in reservations
            if s.get("lan_interface",default_lan)==name]
        neighbors=jrun(["ip","-j","-4","neigh","show","dev",context["device"]])
        # Only local DHCP mode reads the local DHCP lease list.
        cs=inventory(sections,context,leases if source=="local" else "",neighbors,
                     [m for _,l,m in enabled if l==name])
        for c in cs:
            c["lan_interface"]=name
            c["lan_device"]=context["device"]
            c["first24"]=context["first24"]
            c["reservation_source"]=source
            if source=="manual" and not c["registered"]:
                c["reason"]="Add a manual MAC / LAN IPv4 binding first"
            c["networks"]={}
            clients.append(c)
    # Keep disabled/removable rows visible even when a bound interface is down.
    for name,error in context_errors.items():
        macs={s.get("mac","").lower() for s in reservations if s.get("lan_interface",default_lan)==name}
        macs.update(m for _,l,m in enabled if l==name)
        for mac in macs:
            if not MAC.fullmatch(mac):continue
            c={"mac":mac,"name":"","ipv4":"","registered":False,"eligible":False,
               "reason":error,"observed":False,"lan_interface":name,"lan_device":"",
               "first24":"","reservation_source":source,"networks":{}}
            clients.append(c)
    for c in clients:
        for p in profiles:
            requested=(p["id"],c["lan_interface"],c["mac"]) in enabled
            reason=c["reason"] or "; ".join(errors[p["id"]]) or ("" if p["enabled"] else "Network is disabled")
            vip=str(ip.ip_network(p["site_prefix"]).network_address+int(c["ipv4"].split(".")[-1])) if c["eligible"] else ""
            if c["eligible"] and ip.ip_network(p["site_prefix"]).overlaps(ip.ip_network(contexts[c["lan_interface"]]["network"])):
                reason="WG site allocation overlaps this client LAN"
            if vip and run(["ip","-4","route","show","exact",vip+"/32"]).stdout.strip():
                reason="This WG address already has a routed /32 outside the mirror feature"
            c["networks"][p["id"]]={"enabled":requested,
                "eligible":c["eligible"] and not errors[p["id"]] and p["enabled"] and not reason,
                "wg_ipv4":vip,"reason":reason}
    # A VIP is unique across all bound LANs within one WG network.
    for p in profiles:
        assigned={}
        for c in clients:
            n=c["networks"][p["id"]]
            if n["enabled"] and n["eligible"]:assigned.setdefault(n["wg_ipv4"],[]).append(c)
        for c in clients:
            n=c["networks"][p["id"]]
            owners=assigned.get(n["wg_ipv4"],[])
            if owners and any(x["mac"]!=c["mac"] or x["lan_interface"]!=c["lan_interface"] for x in owners):
                n["eligible"]=False
                n["reason"]="This mirror host number is enabled for another client / LAN"
    mappings=[]
    for c in clients:
        for p in profiles:
            n=c["networks"][p["id"]]
            if n["enabled"] and n["eligible"]:
                context=contexts[c["lan_interface"]]
                mappings.append({"network":p["id"],"mac":c["mac"],"lan":c["ipv4"],
                    "vip":n["wg_ipv4"],"lan_interface":c["lan_interface"],"context":context,"mode":source})
    for p in profiles:p["error"]="; ".join(errors[p["id"]])
    return {"version":"1.4.0","lan":t,"contexts":list(contexts.values()),
        "lan_interfaces":list(choices.values()),"reservation_source":source,
        "networks":profiles,"clients":clients,"mappings":mappings}

def nftq(s):
    return json.dumps(str(s))

def scopes(profiles, history):
    found = {}
    for raw in history+[p for p in profiles if p.get("enabled") in ("1",True,1)]:
        try:
            p = normalized_profile(raw)
            for key in ("lan_device","lan_first24"):
                if raw.get(key):
                    p[key]=raw[key]
            if p.get("lan_device") and not DEV.fullmatch(p["lan_device"]):
                continue
            if p.get("lan_first24") and ip.ip_network(p["lan_first24"]).prefixlen!=24:
                continue
        except (ValueError,TypeError,KeyError):
            continue
        k=(p["interface"],p["site_prefix"],p.get("lan_device",""),p.get("lan_first24",""))
        found[k]=p
    return list(found.values())

def rules(s, history):
    """Compile only feature-owned chains, with a LAN scope on every binding."""
    out={c:[] for c in CHAINS}
    profiles={p["id"]:p for p in s["networks"]}
    contexts=s.get("contexts",[s["lan"]])
    for m in s["mappings"]:
        p=profiles[m["network"]]
        t=m.get("context",s["lan"])
        lan=nftq(t["device"])
        wg,real,vip,mac=nftq(p["interface"]),m["lan"],m["vip"],m["mac"]
        remote="{ "+", ".join(p["remote_prefixes"])+" }"
        out["wgclients_dnat"].append(
            f'iifname {wg} ip saddr {remote} ip daddr {vip} counter dnat ip to {real}')
        # Support hairpin and cross-LAN mirror access only from explicitly managed LANs.
        for source in contexts:
            srcdev=nftq(source["device"])
            out["wgclients_dnat"].append(
                f'iifname {srcdev} ip saddr {source["network"]} ip daddr {vip} counter dnat ip to {real}')
            out["wgclients_snat"].append(
                f'iifname {srcdev} oifname {lan} ct status dnat ct original ip daddr {vip} ip daddr {real} counter snat ip to {t["address"]}')
            out["wgclients_forward"].append(
                f'iifname {{ {srcdev}, {lan} }} oifname {{ {srcdev}, {lan} }} ct status dnat ct original ip daddr {vip} ct reply ip saddr {real} counter accept')
        out["wgclients_snat"].append(
            f'iifname {lan} oifname {wg} ip saddr {real} ip daddr {remote} counter snat ip to {vip}')
        # Every inbound mirror flow returns through this router, including clients
        # with an independent WG or policy route. Direct client tunnel flows are
        # not DNATed here and are unaffected.
        out["wgclients_snat"].append(
            f'iifname {wg} oifname {lan} ip saddr {remote} ct status dnat ct original ip daddr {vip} ip daddr {real} counter snat ip to {t["address"]}')
        out["wgclients_forward"] += [
            f'iifname {wg} oifname {lan} ip saddr {remote} ip daddr {real} ct original ip daddr {vip} counter accept',
            f'iifname {wg} oifname {lan} ct status snat ct original ip saddr {real} ct reply ip daddr {vip} counter accept']
        # A non-gateway peer receives routed packets with the upstream gateway's
        # Ethernet source MAC. In manual mode, bind by IP + LAN interface;
        # inventory() still validates the client's MAC against local neighbors.
        # DHCP-server mode retains direct-client L2 source enforcement.
        l2 = "" if m.get("mode", "local") == "manual" else f"ether saddr {mac} "
        if l2:
            out["wgclients_forward"].append(
                f'iifname {lan} oifname {wg} ip saddr {real} ip daddr {remote} ether saddr != {mac} counter drop')
        out["wgclients_forward"] += [
            f'iifname {lan} oifname {wg} {l2}ip saddr {real} ct status dnat ct original ip daddr {vip} ct reply ip saddr {real} counter accept',
            f'iifname {lan} oifname {wg} {l2}ct status snat ct original ip saddr {real} ct reply ip daddr {vip} counter accept',
            f'iifname {lan} oifname {wg} {l2}ip saddr {real} ip daddr {remote} ct state new counter accept']
    scoped=[dict(p,lan_device=t["device"],lan_first24=t["first24"])
            for p in s["networks"] for t in contexts]
    for p in scopes(scoped,history):
        wg=nftq(p["interface"])
        lan=nftq(p.get("lan_device",s["lan"]["device"]))
        first=p.get("lan_first24",s["lan"]["first24"])
        site=ip.ip_network(p["site_prefix"])
        hosts=f"{site.network_address+2}-{site.network_address+254}"
        out["wgclients_forward"] += [
            f'iifname {wg} oifname {lan} ct status dnat ct original ip daddr {hosts} ip daddr {first} counter drop',
            f'iifname {lan} oifname {wg} ct status dnat ct original ip daddr {hosts} ct reply ip saddr {first} counter drop',
            f'iifname {{ {wg}, {lan} }} oifname {{ {wg}, {lan} }} ct status snat ct original ip saddr {first} ct reply ip daddr {hosts} counter drop']
        for source in contexts:
            out["wgclients_forward"].append(
                f'iifname {nftq(source["device"])} oifname {lan} ct status dnat ct original ip daddr {hosts} counter drop')
    return out

def nft_batch(s, history):
    r = rules(s,history)
    return "\n".join([f"flush chain inet fw4 {c}" for c in CHAINS]+
                     [f'add rule inet fw4 {c} {line} comment "wgclients:{c}"'
                      for c in CHAINS for line in r[c]])+"\n"

def sync(force=False):
    try:
        s = snapshot()
    except Exception:
        # Fail closed for our mappings only; never touch unrelated firewall state.
        old = readjson(STATE,{})
        t = old.get("lan")
        if t:
            empty = {"lan":t,"networks":[],"mappings":[]}
            run(["nft","-f","-"],nft_batch(empty,readjson(HISTORY,[])),required=False)
        raise
    history = readjson(HISTORY,[])
    scoped = [dict(p,lan_device=t["device"],lan_first24=t["first24"]) for p in s["networks"] for t in s.get("contexts",[s["lan"]])]
    current = scopes(scoped,history)
    batch = nft_batch(s,current)
    digest = hashlib.sha256(batch.encode()).hexdigest()
    old = readjson(STATE,{})
    live = run(["nft","list","chain","inet","fw4","wgclients_forward"],required=False)
    # A fw4 recreation leaves our chains empty, so do not trust only the disk digest.
    expected = len(rules(s,current)["wgclients_forward"])
    installed = live.returncode==0 and live.stdout.count('comment "wgclients:')==expected
    if force or old.get("digest") != digest or not installed:
        run(["nft","-c","-f","-"],batch)
        run(["nft","-f","-"],batch)
    if history != current:
        atomic(HISTORY,json.dumps(current,indent=2)+"\n")
    state={"ok":True,"digest":digest,"updated":int(time.time()),"mappings":s["mappings"],"lan":s["lan"]}
    atomic(STATE,json.dumps(state)+"\n")
    return state

def status():
    s = snapshot()
    state = readjson(STATE,{})
    applied = {(m["network"],m.get("lan_interface",s["lan"]["interface"]),m["mac"],m["vip"]) for m in state.get("mappings",[])}
    present = run(["nft","list","chain","inet","fw4","wgclients_forward"],required=False).returncode==0
    for c in s["clients"]:
        for net,n in c["networks"].items():
            n["active"] = present and n["enabled"] and n["eligible"] and (net,c["lan_interface"],c["mac"],n["wg_ipv4"]) in applied
    s["runtime"]={"available":present,"last_sync":state.get("updated"),"error":state.get("error","")}
    s["ok"]=True
    return s

def apply_setting(data):
    action=data.get("action")
    s=snapshot()
    old = Path("/etc/config/wgclients").read_text()
    if action=="setClient":
        mac=str(data.get("mac","")).lower()
        net=data.get("network","")
        en=str(data.get("enabled",""))
        if not MAC.fullmatch(mac) or en not in ("0","1"):
            raise ValueError("Invalid MAC or enable flag")
        p=next((p for p in s["networks"] if p["id"]==net),None)
        if not p:
            raise ValueError("Unknown WG network")
        lan_interface=str(data.get("lan_interface") or s["lan"]["interface"])
        if not DEV.fullmatch(lan_interface):raise ValueError("Invalid bound LAN interface")
        c=next((c for c in s["clients"] if c["mac"]==mac and c["lan_interface"]==lan_interface),None)
        if en=="1" and (not c or not c["networks"][net]["eligible"]):
            raise ValueError(c["networks"][net]["reason"] if c else "Add the client in the selected mode first")
        old_sections=[x for x in config("wgclients") if x["type"]=="client" and x.get("network")==net and str(x.get("mac","")).lower()==mac and x.get("lan_interface",s["lan"]["interface"])==lan_interface]
        section=old_sections[0]["id"] if old_sections else "c_"+net+"_"+lan_interface+"_"+mac.replace(":","")
        batch=(f"set wgclients.{section}=client\nset wgclients.{section}.network='{net}'\n"
               f"set wgclients.{section}.lan_interface='{lan_interface}'\nset wgclients.{section}.mac='{mac}'\nset wgclients.{section}.enabled='{en}'\ncommit wgclients\n")
    elif action=="setNetwork":
        p=normalized_profile(data)
        profiles=[x for x in s["networks"] if x["id"]!=p["id"]]+[p]
        if len(profiles)>8:
            raise ValueError("Version 1 supports up to 8 WG networks")
        errors=profile_errors(profiles,s["lan"])
        if p["enabled"] and errors[p["id"]]:
            raise ValueError("; ".join(errors[p["id"]]))
        # Reject additions that would make an existing profile ambiguous as well.
        if any(errors[x["id"]] for x in profiles if x["enabled"]):
            raise ValueError("Network conflicts with an existing enabled profile")
        section=p["id"]
        # All strings have been canonicalized; quote labels with UCI shell syntax.
        quote=shlex.quote
        batch=(f"set wgclients.{section}=network\nset wgclients.{section}.label={quote(p['label'])}\n"
               f"set wgclients.{section}.interface={quote(p['interface'])}\n"
               f"set wgclients.{section}.site_prefix={quote(p['site_prefix'])}\n"
               f"set wgclients.{section}.enabled='{int(p['enabled'])}'\n"
               f"set wgclients.{section}.remote_prefixes={quote(' '.join(p['remote_prefixes']))}\ncommit wgclients\n")
    elif action in ("setReservation","setBinding"):
        if s["reservation_source"]!="manual":
            raise ValueError("Manual bindings are available only in non-DHCP server mode")
        mac=str(data.get("mac","")).lower()
        lan_interface=str(data.get("lan_interface") or s["lan"]["interface"])
        context=topo(lan_interface)
        wg_interfaces=set(run(["wg","show","interfaces"]).stdout.split())
        if context["device"]=="lo" or context["device"] in wg_interfaces:
            raise ValueError("Client binding must use a LAN interface, not a WG interface")
        address=str(data.get("ipv4","")).strip()
        if not address:
            observed=next((c for c in s["clients"] if c["mac"]==mac and c["lan_interface"]==lan_interface),None)
            address=observed["ipv4"] if observed else ""
            if not address:
                seen=jrun(["ip","-j","-4","neigh","show","dev",context["device"]])
                candidates={n["dst"] for n in seen if str(n.get("lladdr","")).lower()==mac
                            and ip.ip_address(n["dst"]) in ip.ip_network(context["first24"])}
                if len(candidates)==1:address=next(iter(candidates))
            if not address:raise ValueError("Enter the LAN IPv4; this MAC has no unique local neighbor address on the selected interface")
        addr=ip.ip_address(address)
        name=str(data.get("name","")).strip()[:64]
        if not MAC.fullmatch(mac) or int(mac[:2],16)&1:
            raise ValueError("Invalid unicast MAC address")
        if addr.version!=4 or addr not in ip.ip_network(context["first24"]) or int(str(addr).split(".")[-1]) not in range(2,255) or str(addr)==context["address"]:
            raise ValueError("Manual LAN IPv4 must be a usable client address in "+context["first24"])
        for c in s["clients"]:
            if c["registered"] and c["lan_interface"]==lan_interface and c["ipv4"]==str(addr) and c["mac"]!=mac:
                raise ValueError("Another manual binding already uses this IPv4")
        section="r_"+lan_interface+"_"+mac.replace(":","")
        batch=(f"set wgclients.{section}=binding\nset wgclients.{section}.mac='{mac}'\n"
               f"set wgclients.{section}.lan_interface='{lan_interface}'\nset wgclients.{section}.ipv4='{addr}'\nset wgclients.{section}.name={shlex.quote(name)}\n"
               f"commit wgclients\n")
    elif action=="setGlobals":
        if any(n["enabled"] for c in s["clients"] for n in c["networks"].values()):
            raise ValueError("Disable all client mappings before changing the managed LAN or mode")
        lan=str(data.get("lan_interface",""))
        source=str(data.get("reservation_source",""))
        if source=="upstream": source="manual"
        topo(lan)
        if source not in ("local","manual"):
            raise ValueError("Invalid reservation source")
        batch=(f"set wgclients.main=globals\nset wgclients.main.lan_interface='{lan}'\n"
               f"set wgclients.main.reservation_source='{source}'\ncommit wgclients\n")
    else:
        raise ValueError("Unsupported operation")
    try:
        run(["uci","-q","batch"],batch)
        sync(True)
    except Exception:
        run(["uci","-q","revert","wgclients"],required=False)
        atomic("/etc/config/wgclients",old)
        sync(True)
        raise
    return {"ok":True}

def main():
    command=sys.argv[1] if len(sys.argv)>1 else "status"
    if command=="watch":
        while True:
            try:
                with open("/var/lock/wgclients.lock","a") as f:
                    fcntl.flock(f,fcntl.LOCK_EX)
                    sync()
            except Exception as e:
                atomic(STATE,json.dumps({"ok":False,"error":str(e),"updated":int(time.time())})+"\n")
            time.sleep(20)
    with open("/var/lock/wgclients.lock","a") as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        if command=="status":
            result=status()
        elif command=="sync":
            result=sync(True)
        elif command=="rpc":
            result=apply_setting(json.loads(sys.argv[2]))
        elif command=="render":
            s=snapshot()
            print(nft_batch(s,readjson(HISTORY,[])))
            return
        else:
            raise ValueError("Unknown command")
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"ok":False,"error":str(e)},ensure_ascii=False))
        sys.exit(1)
