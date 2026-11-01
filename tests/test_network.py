#!/usr/bin/python3
"""Policy and isolated namespace integration tests; no live interface changes."""
import copy, ipaddress as ip, json, os, runpy, subprocess, sys, time
from pathlib import Path

b=runpy.run_path(str(Path(__file__).resolve().parents[1] / "root/usr/libexec/wgclients.py"))
inventory=b["inventory"]
t={"device":"br-lan","address":"10.234.0.1","network":"10.234.0.0/22","first24":"10.234.0.0/24"}
mac="02:00:00:00:00:99"
host={"type":"host","name":"test","mac":[mac],"ip":"10.234.0.99"}
assert inventory([host],t)[0]["eligible"]
for address in ("10.234.1.99","10.234.0.1","10.234.0.255","10.234.0.0","bogus"):
    h=dict(host,ip=address)
    assert not inventory([h],t)[0]["eligible"], address
assert not inventory([],t,"0 "+mac+" 10.234.0.99 test x\n")[0]["eligible"]
assert not inventory([host,dict(host)],t)[0]["eligible"]
assert not inventory([host,dict(host,mac=["02:00:00:00:00:98"])],t)[0]["eligible"]
assert not inventory([host],t,neighbors=[{"dst":"10.234.0.99","lladdr":"02:00:00:00:00:98"}])[0]["eligible"]
assert not inventory([host],t,"0 "+mac+" 10.234.1.99 test x\n")[0]["eligible"]
for prefix in ("10.233.11.0/16","10.233.11.0/25","::/24"):
    try:
        b["normalized_profile"]({"id":"bad","interface":"wg_bjcm","site_prefix":prefix,"remote_prefixes":["10.233.0.0/16"]})
    except ValueError:
        pass
    else:
        raise AssertionError(prefix)
p1=b["normalized_profile"]({"id":"bjcm","interface":"wg_bjcm","site_prefix":"10.233.11.0/24","remote_prefixes":["10.233.0.0/16"],"enabled":"1"})
p2=b["normalized_profile"]({"id":"hbb1","interface":"wg_hbb1","site_prefix":"10.235.11.0/24","remote_prefixes":["10.235.0.0/16"],"enabled":"1"})
# Stub the command runner only for pure topology validation.
b["profile_errors"].__globals__["run"] = lambda *a,**k: None
errors=b["profile_errors"]([p1,p2],t,False)
assert not any(errors.values())
bad=dict(p2,interface="wg_bjcm",remote_prefixes=["10.233.0.0/16","10.235.0.0/16"])
assert all(b["profile_errors"]([p1,bad],t,False).values())
# Restore runner used by other exported functions.
b["profile_errors"].__globals__["run"]=b["run"]
print("PASS: reserved-only, first-/24, collision, lease/MAC and multi-network validation",flush=True)

prefix="wgc-v1-"
names={n:prefix+n for n in ("r","c","d","g","b","h","w")}
created=[]
children=[]

def cmd(args,data=None,check=True,timeout=8):
    p=subprocess.run(args,input=data,text=True,capture_output=True,timeout=timeout)
    if check and p.returncode:
        raise AssertionError(" ".join(args)+": "+p.stderr+p.stdout)
    return p

def ncmd(n,args,**kw):
    return cmd(["ip","netns","exec",names[n]]+args,**kw)

def setup_link(dev, peer, raddr, paddr, pmac=None):
    cmd(["ip","-n",names["r"],"link","add",dev,"type","veth","peer","name","eth0","netns",names[peer]])
    cmd(["ip","-n",names["r"],"addr","add",raddr,"dev",dev])
    cmd(["ip","-n",names["r"],"link","set",dev,"up"])
    if pmac:
        cmd(["ip","-n",names[peer],"link","set","eth0","address",pmac])
    cmd(["ip","-n",names[peer],"addr","add",paddr,"dev","eth0"])
    cmd(["ip","-n",names[peer],"link","set","eth0","up"])

servercode="""import socket
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('0.0.0.0',18099)); s.listen(1)
print('READY',flush=True)
c,a=s.accept(); c.sendall(a[0].encode()); c.close(); s.close()
"""
def exchange(origin,dst,server,source=None,expect=None,works=True):
    p=subprocess.Popen(["ip","netns","exec",names[server],"python3","-u","-c",servercode],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    children.append(p)
    assert p.stdout.readline().strip()=="READY"
    code="import socket; s=socket.create_connection(("+repr(dst)+",18099),timeout=2,source_address="+repr((source,0) if source else None)+"); print(s.recv(100).decode()); s.close()"
    q=ncmd(origin,["python3","-c",code],check=False,timeout=5)
    try:
        if works:
            assert q.returncode==0, q.stderr
            if expect:
                assert q.stdout.strip()==expect,(q.stdout,expect)
        else:
            assert q.returncode!=0, "Unexpected successful connection"
    finally:
        if p.poll() is None:
            p.terminate()
        p.communicate(timeout=3)

def mapping(net):
    return {"network":net["id"],"mac":mac,"lan":"10.234.0.99",
            "vip":str(ip.ip_network(net["site_prefix"]).network_address+99)}

def apply(maps):
    s={"lan":t,"networks":[p1,p2],"mappings":maps}
    batch=b["nft_batch"](s,[p1,p2])
    ncmd("r",["nft","-c","-f","-"],data=batch)
    ncmd("r",["nft","-f","-"],data=batch)

try:
    for key,name in names.items():
        cmd(["ip","netns","add",name])
        created.append(name)
        cmd(["ip","-n",name,"link","set","lo","up"])
    setup_link("br-lan","c","10.234.0.1/22","10.234.0.99/22",mac)
    setup_link("wg_bjcm","b","10.233.11.1/24","10.233.11.2/24")
    setup_link("wg_hbb1","h","10.235.11.1/24","10.235.11.2/24")
    setup_link("wan_test","w","203.0.113.1/24","203.0.113.2/24")
    setup_link("br-lan2","d","10.210.0.1/24","10.210.0.100/24","02:00:00:00:01:00")
    cmd(["ip","-n",names["d"],"route","add","default","via","10.210.0.1"])
    for key,site,remote in (("b","10.233.11","10.233.0"),("h","10.235.11","10.235.0")):
        cmd(["ip","-n",names[key],"addr","add",remote+".2/32","dev","lo"])
        cmd(["ip","-n",names[key],"route","add",site+".99/32","via",site+".1"])
        cmd(["ip","-n",names["r"],"route","add",remote+".0/16","via",site+".2"])
    cmd(["ip","-n",names["c"],"route","add","default","via","10.234.0.1"])
    ncmd("r",["sysctl","-q","-w","net.ipv4.ip_forward=1"])
    defs=(Path(__file__).resolve().parents[1] / "root/etc/nftables.d/70-wgclients.nft").read_text()
    baseline="""table inet fw4 {
""" + defs + """
chain forward {
 type filter hook forward priority 0; policy drop;
 jump wgclients_forward
 ct state established,related accept
 iifname "br-lan" oifname { "wan_test", "wg_bjcm", "br-lan" } accept
 iifname "br-lan2" oifname "wan_test" accept
}
chain standard_nat {
 type nat hook postrouting priority 100; policy accept;
 oifname "wan_test" masquerade
 oifname "wg_bjcm" masquerade
}
}
"""
    ncmd("r",["nft","-f","-"],data=baseline)
    apply([])
    exchange("c","203.0.113.2","w",expect="203.0.113.1")
    exchange("b","10.233.11.99","c",source="10.233.0.2",works=False)
    apply([mapping(p1)])
    exchange("b","10.233.11.99","c",source="10.233.0.2",expect="10.234.0.1")
    exchange("c","10.233.0.2","b",expect="10.233.11.99")
    exchange("h","10.235.11.99","c",source="10.235.0.2",works=False)
    apply([mapping(p2)])
    exchange("h","10.235.11.99","c",source="10.235.0.2",expect="10.234.0.1")
    exchange("c","10.235.0.2","h",expect="10.235.11.99")
    exchange("b","10.233.11.99","c",source="10.233.0.2",works=False)
    apply([mapping(p1),mapping(p2)])
    exchange("c","10.233.0.2","b",expect="10.233.11.99")
    exchange("c","10.235.0.2","h",expect="10.235.11.99")
    exchange("c","10.233.11.99","c",expect="10.234.0.1")
    exchange("c","203.0.113.2","w",expect="203.0.113.1")
    # Unselected client retains normal BJCM masquerading and Internet access.
    cmd(["ip","-n",names["c"],"addr","add","10.234.1.99/22","dev","eth0"])
    exchange("c","10.233.0.2","b",source="10.234.1.99",expect="10.233.11.1")
    exchange("c","203.0.113.2","w",source="10.234.1.99",expect="203.0.113.1")
    # Keep a WG-mapped TCP connection open, then revoke its mapping.
    echo="import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('0.0.0.0',18100)); s.listen(1); print('READY',flush=True); c,a=s.accept(); c.settimeout(8); exec('while True:\\n d=c.recv(10)\\n if not d: break\\n c.sendall(d)')"
    ep=subprocess.Popen(["ip","netns","exec",names["h"],"python3","-u","-c",echo],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    children.append(ep); assert ep.stdout.readline().strip()=="READY"
    clientcode="import socket,sys; s=socket.create_connection(('10.235.0.2',18100),timeout=2); s.sendall(b'one'); print(s.recv(10).decode(),flush=True); sys.stdin.readline(); s.settimeout(2); s.sendall(b'two'); print(s.recv(10).decode(),flush=True)"
    cp=subprocess.Popen(["ip","netns","exec",names["c"],"python3","-u","-c",clientcode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    children.append(cp); assert cp.stdout.readline().strip()=="one"
    apply([mapping(p1)])
    cp.stdin.write("continue\n");cp.stdin.flush()
    cout,cerr=cp.communicate(timeout=5)
    assert cp.returncode!=0 and "two" not in cout,"Revoked connection still passed"
    apply([])
    exchange("h","10.235.11.99","c",source="10.235.0.2",works=False)
    exchange("c","203.0.113.2","w",expect="203.0.113.1")
    print("PASS: A-only, B-only, both networks, inbound/outbound identity, hairpin, unselected clients, disable of established WG flows, Internet isolation",flush=True)
    # Two physically separate client LANs, with independent WG transport links.
    t2={"interface":"lan2","device":"br-lan2","address":"10.210.0.1","network":"10.210.0.0/24","first24":"10.210.0.0/24"}
    a=dict(mapping(p1),lan_interface="lan",context=t)
    d={"network":"hbb1","mac":"02:00:00:00:01:00","lan":"10.210.0.100","vip":"10.235.11.100","lan_interface":"lan2","context":t2}
    cmd(["ip","-n",names["h"],"route","add","10.235.11.100/32","via","10.235.11.1"])
    def multi_apply(ms):
        s={"lan":t,"contexts":[t,t2],"networks":[p1,p2],"mappings":ms}
        history=[dict(p,lan_device=x["device"],lan_first24=x["first24"]) for p in [p1,p2] for x in [t,t2]]
        ncmd("r",["nft","-f","-"],data=b["nft_batch"](s,history))
    multi_apply([a,d])
    exchange("h","10.235.11.100","d",source="10.235.0.2",expect="10.210.0.1")
    exchange("d","10.235.0.2","h",expect="10.235.11.100")
    exchange("c","10.235.11.100","d",expect="10.210.0.1")
    exchange("d","10.233.11.99","c",expect="10.234.0.1")
    exchange("d","203.0.113.2","w",expect="203.0.113.1")
    multi_apply([a])
    exchange("h","10.235.11.100","d",source="10.235.0.2",works=False)
    exchange("b","10.233.11.99","c",source="10.233.0.2",expect="10.234.0.1")
    print("PASS: independent client-LAN bindings, cross-LAN hairpin, per-LAN disable and Internet isolation",flush=True)
    # A non-gateway WG peer receives the upstream gateway's Ethernet MAC.
    # Place a gateway and the existing client on one LAN bridge in the router ns.
    R,G,C=names["r"],names["g"],names["c"]
    cmd(["ip","-n",R,"addr","del","10.234.0.1/22","dev","br-lan"])
    cmd(["ip","-n",R,"link","set","br-lan","name","lan_member"])
    cmd(["ip","-n",R,"link","add","br-lan","type","bridge"])
    cmd(["ip","-n",R,"link","set","lan_member","master","br-lan"])
    cmd(["ip","-n",R,"addr","add","10.234.0.1/22","dev","br-lan"])
    cmd(["ip","-n",R,"link","set","br-lan","up"])
    cmd(["ip","-n",R,"link","add","gw_member","type","veth","peer","name","eth0","netns",G])
    cmd(["ip","-n",R,"link","set","gw_member","master","br-lan"])
    cmd(["ip","-n",R,"link","set","gw_member","up"])
    cmd(["ip","-n",G,"addr","add","10.234.0.254/22","dev","eth0"])
    cmd(["ip","-n",G,"link","set","eth0","up"])
    ncmd("g",["sysctl","-q","-w","net.ipv4.ip_forward=1","net.ipv4.conf.all.send_redirects=0","net.ipv4.conf.eth0.send_redirects=0"])
    ncmd("c",["sysctl","-q","-w","net.ipv4.conf.all.accept_redirects=0","net.ipv4.conf.eth0.accept_redirects=0"])
    cmd(["ip","-n",G,"route","add","10.235.0.0/16","via","10.234.0.1"])
    cmd(["ip","-n",C,"route","add","10.235.0.0/16","via","10.234.0.254"])
    routed=dict(mapping(p2),lan_interface="lan",context=t,mode="local")
    multi_apply([routed])
    exchange("c","10.235.0.2","h",works=False)
    routed["mode"]="manual"
    multi_apply([routed])
    exchange("c","10.235.0.2","h",expect="10.235.11.99")
    exchange("h","10.235.11.99","c",source="10.235.0.2",expect="10.234.0.1")
    exchange("c","203.0.113.2","w",expect="203.0.113.1")
    print("PASS: manual-mode forwarding through an upstream gateway; DHCP-mode MAC enforcement retained",flush=True)
    # Client also has an independent WG path to the remote network.
    cmd(["ip","-n",C,"link","add","client-wg","type","veth","peer","name","native-wg","netns",names["h"]])
    cmd(["ip","-n",C,"addr","add","192.0.2.10/30","dev","client-wg"])
    cmd(["ip","-n",C,"link","set","client-wg","up"])
    cmd(["ip","-n",names["h"],"addr","add","192.0.2.9/30","dev","native-wg"])
    cmd(["ip","-n",names["h"],"link","set","native-wg","up"])
    cmd(["ip","-n",C,"route","replace","10.235.0.0/16","via","192.0.2.9","dev","client-wg"])
    own=dict(mapping(p2),lan_interface="lan",context=t,mode="local")
    multi_apply([own])
    exchange("h","10.235.11.99","c",source="10.235.0.2",expect="10.234.0.1")
    assert "client-wg" in ncmd("c",["ip","route","get","10.235.0.2"]).stdout
    # A connection to the client's own tunnel address keeps its direct path.
    exchange("h","192.0.2.10","c",source="10.235.0.2",expect="10.235.0.2")
    # An established incoming mirrored connection must also stop server-push
    # traffic after membership is disabled.
    pushserver="import socket,sys; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('0.0.0.0',18101)); s.listen(1); print('READY',flush=True); c,a=s.accept(); c.sendall(b'one'); sys.stdin.readline(); c.sendall(b'two'); c.close(); s.close()"
    sp=subprocess.Popen(["ip","netns","exec",names["c"],"python3","-u","-c",pushserver],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    children.append(sp);assert sp.stdout.readline().strip()=="READY"
    pushclient="import socket,sys; s=socket.create_connection(('10.235.11.99',18101),timeout=2,source_address=('10.235.0.2',0)); print(s.recv(10).decode(),flush=True); sys.stdin.readline(); s.settimeout(2); print(s.recv(10).decode(),flush=True)"
    pc=subprocess.Popen(["ip","netns","exec",names["h"],"python3","-u","-c",pushclient],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    children.append(pc);assert pc.stdout.readline().strip()=="one"
    multi_apply([])
    sp.stdin.write("send\n");sp.stdin.flush()
    pc.stdin.write("read\n");pc.stdin.flush()
    textout,err=pc.communicate(timeout=5)
    assert pc.returncode!=0 and "two" not in textout,"Revoked incoming connection leaked server traffic"
    exchange("c","203.0.113.2","w",expect="203.0.113.1")
    print("PASS: reply-via-router preserves an independent client WG route; incoming-flow revocation and Internet isolation",flush=True)
finally:
    for p in children:
        if p.poll() is None:
            p.terminate()
            try:p.communicate(timeout=2)
            except subprocess.TimeoutExpired:p.kill()
    for name in reversed(created):
        cmd(["ip","netns","del",name],check=False)
    print("Isolated test namespaces removed",flush=True)
