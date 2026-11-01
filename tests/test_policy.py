#!/usr/bin/python3
from pathlib import Path
import copy, runpy
from types import SimpleNamespace
b=runpy.run_path(str(Path(__file__).resolve().parents[1] / "root/usr/libexec/wgclients.py"))
g=b["snapshot"].__globals__
keys=["config","topo","jrun","run"]
saved={k:g[k] for k in keys}
t1={"interface":"lan","device":"br-lan","address":"10.234.0.1","network":"10.234.0.0/24","first24":"10.234.0.0/24"}
t2={"interface":"lan2","device":"br-lan2","address":"10.210.0.1","network":"10.210.0.0/24","first24":"10.210.0.0/24"}
m1="02:00:00:00:00:99";m2="02:00:00:00:01:99"
cfg=[
 {"type":"globals","id":"main","lan_interface":"lan","reservation_source":"manual"},
 {"type":"network","id":"a","interface":"wg_a","site_prefix":"10.235.10.0/24","remote_prefixes":["10.235.0.0/16"],"enabled":"1"},
 {"type":"network","id":"b","interface":"wg_b","site_prefix":"172.16.15.0/24","remote_prefixes":["172.16.0.0/16"],"enabled":"1"},
 {"type":"binding","id":"x","lan_interface":"lan","mac":m1,"ipv4":"10.234.0.99"},
 {"type":"binding","id":"y","lan_interface":"lan2","mac":m2,"ipv4":"10.210.0.99"},
 {"type":"client","id":"cx","network":"a","lan_interface":"lan","mac":m1,"enabled":"1"},
 {"type":"client","id":"cy","network":"a","lan_interface":"lan2","mac":m2,"enabled":"1"}]
up={"lan":t1,"lan2":t2}
def jrun(args):
 if args[0]=="ip":return []
 return {"interface":[{"interface":k,"up":True,"proto":"static","l3_device":v["device"],"ipv4-address":[{"address":v["address"],"mask":24}]} for k,v in up.items()]}
try:
 g["config"]=lambda name: cfg if name=="wgclients" else []
 g["topo"]=lambda name="lan":up[name]
 g["jrun"]=jrun
 g["run"]=lambda *a,**k:SimpleNamespace(stdout="",returncode=0)
 s=b["snapshot"](False)
 assert not s["mappings"],s
 assert all("another client" in c["networks"]["a"]["reason"] for c in s["clients"])
 cfg[-1]["network"]="b"
 s=b["snapshot"](False)
 assert len(s["mappings"])==2 and {m["context"]["device"] for m in s["mappings"]}=={"br-lan","br-lan2"}
 del up["lan"]
 s=b["snapshot"](False)
 assert len(s["mappings"])==1 and s["mappings"][0]["lan_interface"]=="lan2"
 print("PASS: duplicate VIP across LANs rejected; independent per-LAN/per-WG bindings; loss of one LAN preserves the other")
finally:
 for k,v in saved.items():g[k]=v
