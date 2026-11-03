const args = typeof process !== 'undefined' ? process.argv.slice(2) : scriptArgs.slice(1);
const readFile = typeof require === 'function' ? p => require('fs').readFileSync(p, 'utf8') : p => std.loadFile(p);
const printResult = typeof print === 'function' ? print : console.log;
function assert(ok, message) { if (!ok) throw new Error(message); }
class Element {
    constructor(tag, attrs, children) {
        this.tag = tag; this.attrs = attrs || {}; this.children = []; this.parent = null;
        this.textContent = '';
        this.append(children);
    }
    append(children) {
        if (children == null) return;
        if (Array.isArray(children)) { children.forEach(c => this.append(c)); return; }
        if (typeof children === 'object') this.appendChild(children);
        else this.children.push(String(children));
    }
    appendChild(child) {
        if (child.parent) child.parent.children.splice(child.parent.children.indexOf(child), 1);
        child.parent = this; this.children.push(child); return child;
    }
    setAttribute(name, value) { this.attrs[name] = value; }
}
function E(tag, attrs, children) { return new Element(tag, attrs, children); }
function find(node, tag) {
    if (node.tag === tag) return node;
    for (const c of node.children || []) if (typeof c === 'object') { const found = find(c, tag); if (found) return found; }
}
const calls = [];
const rpc = { declare: spec => (...args) => { calls.push([spec.method, args]); return Promise.resolve({ok: true}); } };
const source = readFile(args[0] || 'htdocs/luci-static/resources/view/network/wgclients_v1_4_2.js');
const view = new Function('view', 'rpc', 'ui', 'E', '_', 'window', source)(
    {extend: o => o}, rpc, {}, E, s => s, {location:{reload: () => {}}});
function client(name, ip, wg, extra = {}) {
    return Object.assign({name, ipv4:ip, mac:name, lan_interface:'lan', eligible:true,
        networks:{test:{wg_ipv4:wg, eligible:true}}}, extra);
}
const base = {ok:true, lan:{first24:'192.168.1.0/24',interface:'lan',device:'br-lan'},
    reservation_source:'local', runtime:{available:true}, networks:[{id:'test',label:'WG test',remote_prefixes:[]}]};
const data = Object.assign({}, base, {clients:[
    client('Bravo','192.168.1.100','10.233.13.100'),
    client('alpha','192.168.1.2','10.233.13.2'),
    client('Charlie','',''),
    client('Delta','192.168.2.1','10.233.14.1'),
    client('alpha','192.168.1.2','10.233.13.2',{lan_interface:'lan2',mac:'zz'})
]});
const table = find(view.render(data), 'table');
const body = find(table,'tbody');
const headings = find(table,'thead').children[0].children;
const original = body.children.slice();
const order = () => body.children.map(row => original.indexOf(row)).join(',');
function click(i) { headings[i].attrs.click(); }
assert(order() === '0,1,2,3,4', 'initial order preserved');
click(2); assert(order() === '1,4,0,3,2', 'numeric IPv4 ascending, ties stable, missing last');
assert(headings[2].attrs['aria-sort'] === 'ascending', 'ascending accessibility state');
click(2); assert(order() === '3,0,1,4,2', 'IPv4 descending and missing last');
click(5); assert(order() === '1,4,0,3,2', 'WG IPv4 ascending');
assert(headings[2].attrs['aria-sort'] === 'none', 'previous header state reset');
click(5); assert(order() === '3,0,1,4,2', 'WG IPv4 descending');
click(0); assert(order() === '1,4,0,2,3', 'case insensitive names');
click(0); assert(order() === '3,2,0,1,4', 'name descending');
for (let i = 0; i < headings.length; i++) { click(i); click(i); }
assert(calls.length === 0, 'sorting never calls mutation RPC');
const row = original[0];
const action = find(row.children[5], 'button');
action.attrs.click();
assert(calls.length === 1 && calls[0][0] === 'setClient' &&
    calls[0][1].join(',') === 'test,Bravo,1,lan', 'action retains its original client after sorting');
for (const clients of [[], [data.clients[0]]]) {
    const t = find(view.render(Object.assign({}, base, {clients})), 'table');
    for (const h of find(t,'thead').children[0].children) h.attrs.click();
    assert(find(t,'tbody').children.length === clients.length, 'empty/single client table');
}
const live = args[1] ? JSON.parse(readFile(args[1])) : data;
const liveTable = find(view.render(live), 'table');
const liveBody = find(liveTable, 'tbody');
const liveRows = liveBody.children.slice();
for (const h of find(liveTable,'thead').children[0].children) {
    h.attrs.click(); h.attrs.click();
    assert(liveBody.children.length === liveRows.length && liveRows.every(r => liveBody.children.includes(r)), 'live rows preserved');
}
printResult('PASS: numeric LAN/WG IPs, both directions, stable ties, missing values, names, all headers, accessibility state, RPC isolation, row actions, empty/single rows, and ' + liveRows.length + ' live clients');

const storageKey = 'luci.wgclients.clientSort';
const stored = new Map();
const browser = {
    localStorage: {getItem: k => stored.get(k) || null, setItem: (k,v) => stored.set(k,v)},
    location: {reload: () => {}}
};
function makeView(browserWindow) {
    return new Function('view', 'rpc', 'ui', 'E', '_', 'window', source)(
        {extend: o => o}, rpc, {}, E, s => s, browserWindow);
}
const savedView = makeView(browser);
function savedTable(d = data) { return find(savedView.render(d), 'table'); }
function names(t) {
    return find(t, 'tbody').children.map(row => find(row.children[0], 'strong').children[0]).join(',');
}
function headingsOf(t) { return find(t,'thead').children[0].children; }
let savedTableEl = savedTable();
headingsOf(savedTableEl)[2].attrs.click();
assert(JSON.parse(stored.get(storageKey)).column === 'ipv4', 'saved stable LAN IP column ID');
assert(JSON.parse(stored.get(storageKey)).descending === false, 'save ascending preference');
savedTableEl = savedTable();
assert(names(savedTableEl) === 'alpha,alpha,Bravo,Delta,Charlie', 'ascending restored on revisit');
assert(headingsOf(savedTableEl)[2].attrs['aria-sort'] === 'ascending', 'restored ascending indicator');
headingsOf(savedTableEl)[2].attrs.click();
assert(names(savedTableEl) === 'Delta,Bravo,alpha,alpha,Charlie', 'first click after restore toggles descending');
assert(JSON.parse(stored.get(storageKey)).descending === true, 'save descending preference');
savedTableEl = savedTable();
assert(names(savedTableEl) === 'Delta,Bravo,alpha,alpha,Charlie', 'descending restored without toggling');
assert(headingsOf(savedTableEl)[2].attrs['aria-sort'] === 'descending', 'restored descending indicator');
async function testToggleReload() {
    let reloaded = null;
    browser.location.reload = () => { reloaded = savedTable(); };
    const action = find(find(savedTableEl, 'tbody').children[0].children[5], 'button');
    action.attrs.click();
    await Promise.resolve();
    await Promise.resolve();
    assert(reloaded && names(reloaded) === 'Delta,Bravo,alpha,alpha,Charlie',
        'successful Enable/Disable reload restores exact previous sort');
    headingsOf(reloaded)[5].attrs.click();
    assert(JSON.parse(stored.get(storageKey)).column === 'network:test', 'WG ID stored instead of index or label');
    const reordered = Object.assign({}, data, {networks:[
        {id:'new',label:'A different network'}, {id:'test',label:'Renamed WG network'}
    ]});
    let t = savedTable(reordered);
    assert(headingsOf(t)[6].attrs['aria-sort'] === 'ascending', 'WG preference follows stable ID after reorder/rename');
    assert(names(t) === 'alpha,alpha,Bravo,Delta,Charlie', 'WG ordering restored after reorder');
    t = savedTable(Object.assign({}, data, {networks:[]}));
    assert(names(t) === 'Bravo,alpha,Charlie,Delta,alpha', 'removed WG column safely falls back');
    for (const invalid of ['{bad json', 'null', '[]',
        '{"column":"ipv4","descending":"false"}', '{"column":"missing","descending":true}']) {
        stored.set(storageKey, invalid);
        t = savedTable();
        assert(names(t) === 'Bravo,alpha,Charlie,Delta,alpha', 'invalid preference safely ignored: ' + invalid);
    }
    const blocked = makeView({
        get localStorage() { throw new Error('Storage blocked'); },
        location: {reload: () => {}}
    });
    t = find(blocked.render(data), 'table');
    headingsOf(t)[2].attrs.click();
    assert(names(t) === 'alpha,alpha,Bravo,Delta,Charlie', 'blocked storage still permits sorting');
    const writeBlocked = makeView({
        localStorage: {
            getItem: () => '{"column":"ipv4","descending":true}',
            setItem: () => { throw new Error('Quota exceeded'); }
        },
        location: {reload: () => {}}
    });
    t = find(writeBlocked.render(data), 'table');
    assert(names(t) === 'Delta,Bravo,alpha,alpha,Charlie', 'restore works when storage writes fail');
    printResult('PASS: saved sort, reload after Enable/Disable, revisit, restored direction/toggle, stable WG IDs, removed columns, malformed data, and blocked/quota-limited storage');
}
testToggleReload().catch(e => { throw e; });
