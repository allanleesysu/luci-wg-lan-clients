'use strict';
'require view';
'require rpc';
'require ui';

var getClients = rpc.declare({ object: 'luci.wgclients', method: 'getClients', expect: { '': {} } });
var setClient = rpc.declare({
    object: 'luci.wgclients', method: 'setClient',
    params: [ 'network', 'mac', 'enabled', 'lan_interface' ], expect: { '': {} }
});
var setNetwork = rpc.declare({
    object: 'luci.wgclients', method: 'setNetwork',
    params: [ 'id', 'label', 'interface', 'site_prefix', 'remote_prefixes', 'enabled' ],
    expect: { '': {} }
});

var setGlobals = rpc.declare({
    object:'luci.wgclients', method:'setGlobals',
    params:['lan_interface','reservation_source'], expect:{'':{}}
});
var setBinding = rpc.declare({
    object:'luci.wgclients', method:'setBinding',
    params:['mac','ipv4','name','lan_interface'], expect:{'':{}}
});
function editBinding(c, data) {
    c=c||{};
    var mac=E('input',{'class':'cbi-input-text',value:c.mac||'',placeholder:'aa:bb:cc:dd:ee:ff'});
    var addr=E('input',{'class':'cbi-input-text',value:c.ipv4||'',placeholder:_('Optional if MAC is observed locally')});
    var name=E('input',{'class':'cbi-input-text',value:c.name||''});
    var iface=E('select',{'class':'cbi-input-select'});
    (data.lan_interfaces||[data.lan]).forEach(function(x){
        iface.appendChild(E('option',{value:x.interface},x.interface+' / '+x.device+' ('+x.first24+')'));
    });
    iface.value=c.lan_interface||data.lan.interface;
    function autofill() {
        var observed=(data.clients||[]).find(function(x){
            return x.mac===mac.value.trim().toLowerCase() && x.lan_interface===iface.value;
        });
        if(observed && observed.ipv4)addr.value=observed.ipv4;
    }
    iface.addEventListener('change',function(){addr.value='';autofill();});
    mac.addEventListener('change',function(){
        autofill();
    });
    var save=E('button',{'class':'btn cbi-button-positive',click:function(){
        save.disabled=true;
        setBinding(mac.value.trim(),addr.value.trim(),name.value.trim(),iface.value)
            .then(success).catch(function(e){save.disabled=false;notify(e);});
    }},_('Save client'));
    ui.showModal(_('Manual LAN client'),[
        E('p',{},_('Enter the client MAC. The LAN IPv4 can be filled from the local neighbor table; enter it manually for an offline client. The address must remain stable and be in the first LAN /24. This client-side LAN is independent of the WG transport uplink. No upstream DHCP information is fetched.')),
        E('p',{},[_('Client-side LAN interface'),E('br'),iface]),
        E('p',{},[_('MAC address'),E('br'),mac]),
        E('p',{},[_('LAN IPv4'),E('br'),addr]),
        E('p',{},[_('Name'),E('br'),name]),
        E('div',{'class':'right'},[E('button',{'class':'btn',click:ui.hideModal},_('Cancel')),' ',save])
    ]);
}
function editGlobals(data) {
    var lan=E('input',{'class':'cbi-input-text',value:data.lan.interface||'lan'});
    var save=E('button',{'class':'btn cbi-button-positive',click:function(){
        save.disabled=true;
        setGlobals(lan.value.trim(),data.reservation_source).then(success)
            .catch(function(e){save.disabled=false;notify(e);});
    }},_('Save'));
    ui.showModal(_('Managed LAN'),[
        E('p',{},_('Select the DHCP-mode LAN, or the default LAN for new manual clients. Manual clients may each bind a different LAN interface. Disable all client mappings before changing this default.')),
        E('p',{},[_('Logical LAN interface'),E('br'),lan]),
        E('div',{'class':'right'},[E('button',{'class':'btn',click:ui.hideModal},_('Cancel')),' ',save])
    ]);
}

function cell(value) {
    return E('td', { 'class': 'td' }, value);
}
function notify(error) {
    ui.addNotification(null, E('p', {}, error.message || String(error)));
}
function success(result) {
    if (!result.ok)
        throw new Error(result.error || _('Unable to apply WG settings'));
    window.location.reload();
}
function editNetwork(profile) {
    var p = profile || {};
    var id = E('input', { 'class': 'cbi-input-text', value: p.id || '', maxlength: 16 });
    if (p.id) id.disabled = true;
    var label = E('input', { 'class': 'cbi-input-text', value: p.label || '', maxlength: 64 });
    var iface = E('input', { 'class': 'cbi-input-text', value: p.interface || '', placeholder: 'wg_bjcm' });
    var site = E('input', { 'class': 'cbi-input-text', value: p.site_prefix || '', placeholder: '10.233.11.0/24' });
    var remote = E('input', {
        'class': 'cbi-input-text', value: (p.remote_prefixes || []).join(' '),
        placeholder: '10.233.0.0/16'
    });
    var enabled = E('input', { type: 'checkbox' });
    enabled.checked = p.enabled === true;
    function row(title, input) {
        return E('div', { style: 'margin-bottom: .75em' }, [
            E('label', { style: 'display:block; font-weight:bold' }, title), input
        ]);
    }
    var save = E('button', {
        'class': 'btn cbi-button-positive',
        click: function() {
            save.disabled = true;
            setNetwork(id.value.trim(), label.value.trim(), iface.value.trim(),
                site.value.trim(), remote.value.trim(), enabled.checked ? '1' : '0')
                .then(success).catch(function(e) { save.disabled = false; notify(e); });
        }
    }, _('Save network'));
    ui.showModal(p.id ? _('Edit WG network') : _('Add WG network'), [
        E('p', {}, _('Uses an existing WireGuard interface and routes. This page does not create or reconfigure tunnels. Each site allocation must be a /24; remote ranges must include it. Overlapping destination ranges on the same interface are rejected.')),
        row(_('Network ID'), id), row(_('Display name'), label),
        row(_('Existing WG interface'), iface), row(_('Site allocation (/24)'), site),
        row(_('Remote WG ranges (space separated)'), remote), row(_('Network enabled'), enabled),
        E('div', { 'class': 'right' }, [
            E('button', { 'class': 'btn', click: ui.hideModal }, _('Cancel')), ' ', save
        ])
    ]);
}

return view.extend({
    load: function() { return getClients(); },
    render: function(data) {
        if (!data.ok)
            return E('div', {}, [ E('h2', {}, _('WG LAN Clients')),
                E('p', { 'class': 'alert-message warning' }, data.error || _('Backend unavailable')) ]);
        var networks = data.networks || [];
        var root = E('div', {}, [
            E('h2', {}, _('WG LAN Clients')),
            E('p', {}, _('Enable a separate address mirror for each client and WG network. Clients keep their LAN addresses and need no network changes when CVR is their gateway. DHCP server mode uses local reservations; non-DHCP server mode uses manual MAC / IP bindings. Clients must be in the first LAN /24; the host number is mirrored automatically.')),
            E('p', {}, _('Default LAN block: ') + data.lan.first24 +
                ' · ' + _('Host numbers: .2–.254') +
                ' · ' + _('Client firewall rules still apply to incoming WG connections.'))
        ]);
        root.appendChild(E('p',{},[
            _('Managed LAN: '),E('code',{},data.lan.interface+' / '+data.lan.device),' · ',
            E('button',{'class':'btn',click:function(){editGlobals(data);}},_('Select LAN'))
        ]));
        var mode=E('select',{'class':'cbi-input-select'},[
            E('option',{value:'local'},_('DHCP server mode')),
            E('option',{value:'manual'},_('Non-DHCP server mode — manual MAC clients'))
        ]);
        mode.value=data.reservation_source;
        var applyMode=E('button',{'class':'btn cbi-button-apply',click:function(){
            applyMode.disabled=true;
            setGlobals(data.lan.interface,mode.value).then(success)
                .catch(function(e){applyMode.disabled=false;notify(e);});
        }},_('Apply mode'));
        root.appendChild(E('div',{'class':'cbi-section'},[
            E('strong',{},_('Master mode: ')),mode,' ',applyMode,
            E('p',{},data.reservation_source==='local'
                ? _('Only enabled local DHCP reservations are eligible.')
                : _('Add clients manually by MAC. No upstream DHCP server is queried.'))
        ]));
        if (data.reservation_source==='manual')
            root.appendChild(E('p',{},E('button',{'class':'btn cbi-button-add',
                click:function(){editBinding(null,data);}},_('Add manual client (MAC)'))));
        if (!data.runtime.available || data.runtime.error)
            root.appendChild(E('p', { 'class': 'alert-message warning' },
                data.runtime.error || _('Mapping firewall is not installed')));
        var netbox = E('div', { 'class': 'cbi-section' }, [ E('h3', {}, _('WG networks')) ]);
        networks.forEach(function(p) {
            netbox.appendChild(E('div', { style: 'margin-bottom:.75em' }, [
                E('strong', {}, p.label + ' '), E('code', {}, p.site_prefix), ' · ',
                E('code', {}, p.interface), ' · ',
                p.enabled && !p.error ? _('Ready') : _('Disabled / pending'),
                p.error ? E('div', { style:'margin:.25em 0; color:var(--text-color-secondary)' }, p.error) : '',
                ' ', E('button', {
                    'class': 'btn cbi-button-neutral',
                    click: function() { editNetwork(p); }
                }, _('Configure'))
            ]));
        });
        netbox.appendChild(E('button', {
            'class': 'btn cbi-button-add', click: function() { editNetwork(null); }
        }, _('Add WG network')));
        root.appendChild(netbox);
        var table = E('table', { 'class':'table cbi-section-table' });
        var header = E('tr', { 'class':'tr table-titles' });
        var columns = [
            { key: 'client', label: _('Client / reservation'), value: function(c) { return c.name || _('Unknown'); } },
            { key: 'lan', label: _('Bound LAN'), value: function(c) { return c.lan_interface; } },
            { key: 'ipv4', label: _('LAN IPv4'), ip: true, value: function(c) { return c.ipv4; } },
            { key: 'mac', label: _('MAC'), value: function(c) { return c.mac; } },
            { key: 'eligibility', label: _('Eligibility'), value: function(c) { return c.eligible ? _('Eligible') : c.reason; } }
        ];
        networks.forEach(function(p) {
            columns.push({ key: 'network:' + p.id, label: p.label, ip: true, value: function(c) {
                return (c.networks[p.id] || {}).wg_ipv4;
            } });
        });
        var sortStorageKey = 'luci.wgclients.clientSort';
        var rows = [];
        var sortColumn = -1;
        var sortDescending = false;
        function sortValue(value, ip) {
            if (value == null || value === '' || value === '—') return null;
            if (!ip) return String(value).toLowerCase();
            var parts = String(value).split('.');
            if (parts.length !== 4 || parts.some(function(part) {
                return !/^\d{1,3}$/.test(part) || Number(part) > 255;
            })) return null;
            return parts.reduce(function(total, part) { return total * 256 + Number(part); }, 0);
        }
        function sortRows(index, descending) {
            sortDescending = typeof descending === 'boolean'
                ? descending : (sortColumn === index ? !sortDescending : false);
            sortColumn = index;
            var column = columns[index];
            rows.sort(function(a, b) {
                var av = sortValue(column.value(a.client), column.ip);
                var bv = sortValue(column.value(b.client), column.ip);
                // Keep missing addresses last in either direction and equal values stable.
                if (av === null || bv === null)
                    return av === bv ? a.index - b.index : (av === null ? 1 : -1);
                var order = column.ip ? av - bv : av.localeCompare(bv, undefined, { numeric: true });
                return (sortDescending ? -order : order) || a.index - b.index;
            });
            rows.forEach(function(entry) { body.appendChild(entry.row); });
            columns.forEach(function(col, i) {
                col.heading.setAttribute('aria-sort', i === index
                    ? (sortDescending ? 'descending' : 'ascending') : 'none');
                col.indicator.textContent = i === index ? (sortDescending ? ' ▼' : ' ▲') : ' ↕';
            });
            try {
                window.localStorage.setItem(sortStorageKey, JSON.stringify({
                    column: column.key, descending: sortDescending
                }));
            } catch (e) {
                // Sorting still works when browser storage is unavailable.
            }
        }
        columns.forEach(function(column, index) {
            column.indicator = E('span', { 'aria-hidden': 'true' }, ' ↕');
            column.heading = E('th', { 'class': 'th', scope: 'col', 'aria-sort': 'none',
                style: 'cursor:pointer', click: function() { sortRows(index); } },
                E('button', {
                    type: 'button',
                    style: 'font:inherit;color:inherit;background:transparent;border:0;padding:0;cursor:pointer;text-align:inherit;width:100%',
                    title: _('Sort by') + ' ' + column.label
                }, [ column.label, column.indicator ]));
            header.appendChild(column.heading);
        });
        table.appendChild(E('thead', {}, header));
        var body = E('tbody');
        (data.clients || []).forEach(function(c, index) {
            var row = E('tr', { 'class':'tr cbi-section-table-row' }, [
                cell(E('div', {}, [
                    E('strong', {}, c.name || _('Unknown')),
                    E('div', {}, c.registered ? (c.reservation_source==='manual' ? _('Manual MAC / IP binding') : _('Static DHCP reservation')) : _('Dynamic / unreserved')),
                    data.reservation_source==='manual' ? E('button',{'class':'btn',click:function(){editBinding(c,data);}},_('Add / edit client')) : ''
                ])),
                cell(E('div',{},[E('code',{},c.lan_interface||''),E('div',{},c.lan_device||''),E('small',{},c.first24||'')])),
                cell(E('div', {}, [ E('code', {}, c.ipv4 || '—'),
                    E('div', {}, c.observed ? _('Observed on LAN') : _('Not currently observed')) ])),
                cell(E('code', {}, c.mac)),
                cell(c.eligible ? _('Eligible') : c.reason)
            ]);
            networks.forEach(function(p) {
                var n = c.networks[p.id] || {};
                var button = E('button', {
                    'class':'btn ' + (n.active ? 'cbi-button-positive' : 'cbi-button-neutral'),
                    title: n.reason || '',
                    click: function() {
                        button.disabled = true;
                        setClient(p.id, c.mac, n.enabled ? '0' : '1',c.lan_interface).then(success)
                            .catch(function(e) { button.disabled = false; notify(e); });
                    }
                }, n.active ? _('Enabled') : (n.enabled ? _('Enabled / pending') : _('Disabled')));
                button.disabled = !n.enabled && !n.eligible;
                row.appendChild(cell(E('div', {}, [
                    E('code', {}, n.wg_ipv4 || '—'), E('br'), button,
                    !n.eligible && n.reason ? E('div', { style:'font-size:.85em; margin-top:.3em' }, n.reason) : ''
                ])));
            });
            rows.push({ client: c, row: row, index: index });
            body.appendChild(row);
        });
        table.appendChild(body);
        try {
            var savedSort = JSON.parse(window.localStorage.getItem(sortStorageKey));
            if (savedSort && typeof savedSort.column === 'string' &&
                typeof savedSort.descending === 'boolean') {
                var savedIndex = columns.findIndex(function(column) {
                    return column.key === savedSort.column;
                });
                if (savedIndex >= 0) sortRows(savedIndex, savedSort.descending);
            }
        } catch (e) {
            // Ignore stale or malformed preferences and blocked storage.
        }
        root.appendChild(E('h3', {}, _('Client membership')));
        root.appendChild(table);
        root.appendChild(E('p', {}, [
            E('button', { 'class':'btn', click:function() { window.location.reload(); } }, _('Refresh')),
            ' ', _('Switches apply to WG mappings only. Ordinary LAN / Internet traffic and DHCP reservations are not changed. Existing mapped WG connections are blocked when their mapping is disabled.')
        ]));
        return root;
    },
    handleSaveApply: null,
    handleSave: null,
    handleReset: null
});
