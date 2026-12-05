'use strict';const $=id=>document.getElementById(id);const form=$('config');const labels={baseline:'Baseline',scalar:'Controle scalar','avx2-single':'AVX2 Single','avx2-multi':'AVX2 Multi v1','avx2-lpc-fast':'AVX2 LPC Fast','avx2-multi-fast':'AVX2 Multi Fast','avx2-pitch':'AVX2 Pitch','avx2-fixed':'AVX2 Fixed Corr','avx2-adaptive':'AVX2 Adaptive Corr','avx2-combined':'AVX2 Combinado','avx2-combined-multi':'AVX2 Combinado + Multi','avx2-auto':'AVX2 Auto (híbrido)','baseline-o2':'GCC O2','baseline-native':'GCC O3 native','baseline-novec':'GCC sem autovetor','baseline-lto':'GCC native + LTO','baseline-pgo':'GCC PGO'};let points=[],lastKey='',lastElapsed=-1,lastRunKey='',lastResultsKey='',machine=null;const fmt=(v,d=1)=>Number.isFinite(Number(v))?Number(v).toLocaleString('pt-BR',{maximumFractionDigits:d}):'—';const api=async(p,options)=>{const res=await fetch(p,options);const data=await res.json();if(!res.ok)throw Error(data.error||`HTTP ${res.status}`);return data};const post=(p,data)=>api(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});function cell(tr,v,cls){let td=document.createElement('td');td.textContent=v;if(cls)td.className=cls;tr.append(td)}function clear(node){node.replaceChildren()}function text(id,v){$(id).textContent=v}const singleChannelEngines = new Set(['baseline', 'scalar', 'avx2-pitch', 'avx2-fixed', 'avx2-adaptive', 'avx2-combined']);
const pipelineLabels = {
    full: 'Pipeline completo', channel: 'Codec e canais', g711: 'Codec e G.711',
    codec: 'Codec puro', scheduler: 'Scheduler isolado',
};

function config() {
    const f = new FormData(form);
    const d = {};
    for (const key of ['calls', 'workers', 'seconds', 'warmup', 'ptime', 'batch', 'seed', 'repeat']) {
        d[key] = Number(f.get(key));
    }
    for (const key of ['law', 'direction', 'traffic', 'audio', 'wav', 'affinity_policy', 'pipeline', 'timer']) {
        d[key] = f.get(key) || '';
    }
    d.mode = form.mode.value;
    for (const key of ['sweep', 'profile', 'telemetry', 'checksum']) d[key] = f.has(key);
    d.cpus = d.affinity_policy === 'manual' ? f.get('cpus').replace(/\s/g, '') : '';
    d.numa = d.affinity_policy === 'numa' && f.get('numa') !== '' ? Number(f.get('numa')) : -1;
    d.scheduler_work = d.pipeline === 'scheduler' ? Number(f.get('scheduler_work')) : 0;
    d.max_calls = d.sweep ? Number(f.get('max_calls')) : d.calls;
    d.engines = f.getAll('engines');
    return d;
}

function codecControl() {
    return ['codec', 'g711'].includes(form.pipeline.value);
}

function toggles() {
    const policy = form.affinity_policy.value;
    $('wavlabel').hidden = form.audio.value !== 'wav';
    $('cpuslabel').hidden = policy !== 'manual';
    form.cpus.required = policy === 'manual';
    $('numalabel').hidden = policy !== 'numa';
    $('schedulerlabel').hidden = form.pipeline.value !== 'scheduler';
    const control = codecControl();
    form.mode.disabled = control;
    form.profile.disabled = control;
    if (control) {
        form.mode.value = 'throughput';
        form.profile.checked = false;
    }
    $('timerlabel').hidden = form.mode.value === 'throughput';
    form.sweep.disabled = form.mode.value === 'throughput' || form.profile.checked
        || form.pipeline.value !== 'full' || !form.telemetry.checked;
    if (form.sweep.disabled) form.sweep.checked = false;
    $('maxlabel').hidden = !form.sweep.checked;
    updateEngineAvailability();
}
form.addEventListener('change',toggles);form.addEventListener('submit',async e=>{e.preventDefault();text('formerror','');try{await post('/api/start',config());points=[];lastElapsed=-1;lastKey='';lastResultsKey='';$('start').disabled=true;$('stop').disabled=false;await poll()}catch(e){text('formerror',e.message)}});$('stop').onclick=async()=>{try{await post('/api/cancel',{});$('stop').disabled=true}catch(e){text('formerror',e.message)}};
function draw(){const c=$('chart'),w=c.clientWidth,h=190,dpr=window.devicePixelRatio||1;c.width=w*dpr;c.height=h*dpr;let ctx=c.getContext('2d');ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);let pad=42,m=Math.max(1,...points.map(p=>p.y))*1.08,dx=Math.max(10,...points.map(p=>p.x));ctx.font='10px monospace';ctx.strokeStyle='#263345';ctx.fillStyle='#92a3b9';for(let i=0;i<=4;i++){let y=12+(h-34)*i/4;ctx.beginPath();ctx.moveTo(pad,y);ctx.lineTo(w-12,y);ctx.stroke();ctx.fillText(fmt(m*(1-i/4),0),3,y+3)}if(points.length){ctx.beginPath();points.forEach((p,i)=>{let x=pad+(w-pad-12)*p.x/dx,y=12+(h-34)*(1-p.y/m);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.strokeStyle='#55b8f6';ctx.lineWidth=2;ctx.stroke()}ctx.fillText('0 s',pad,h-5);ctx.fillText(fmt(dx,0)+' s',w-45,h-5)}window.addEventListener('resize',draw);
function workerBars(record) {
    const node = $('workers');
    clear(node);
    if (!record) {
        node.textContent = 'Selecione uma execução.';
        return;
    }
    for (const worker of record.metrics.workers) {
        const row = document.createElement('div');
        row.className = 'workerrow';
        const title = document.createElement('span');
        title.textContent = 'Worker ' + worker.id;
        const bar = document.createElement('div');
        bar.className = 'bar';
        const fill = document.createElement('i');
        fill.style.width = Math.min(100, worker.cpu_percent) + '%';
        bar.append(fill);
        const value = document.createElement('span');
        value.textContent = fmt(worker.cpu_percent) + '% · ' + fmt(worker.frames, 0) + ' frames'
            + (worker.cpu_id != null ? ' · CPU ' + worker.cpu_id : worker.pinned ? ' · fixo' : '');
        row.append(title, bar, value);
        node.append(row);
    }
}

function median(values) {
    const sorted = [...values].sort((a, b) => a - b);
    const middle = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

const legacyEnvironment = 'historical';

function environment(record) {
    return record.environment || record.machine?.environment || legacyEnvironment;
}

function environmentLabel(id) {
    const known = {
        [legacyEnvironment]: 'Histórico sem ambiente registrado',
        local: 'Local',
        'windows-amd-5950x': 'Windows · AMD Ryzen 9 5950X',
        'docker-linux-amd-5950x': 'Docker Linux · AMD Ryzen 9 5950X',
        'aws-intel-8259cl': 'AWS Linux · Intel Xeon 8259CL',
    };
    return known[id] || id;
}

function affinityPolicy(config) {
    return config.affinity_policy ?? (config.affinity ? 'logical' : 'none');
}

function comparisonKey(record) {
    const c = record.config;
    const m = record.metrics;
    const hardware = record.machine || {};
    const policy = affinityPolicy(c);
    return JSON.stringify([
        record.version, record.commit, m.metrics_schema, environment(record), hardware.os,
        hardware.model_name || hardware.cpu, hardware.logical_cpus, hardware.physical_cores,
        record.calls, c.workers, c.seconds, c.warmup, c.mode, c.direction,
        c.law, c.ptime, c.batch, c.traffic, c.audio, c.wav, c.seed,
        record.dataset_sha256 ?? c.dataset_sha256 ?? record.dataset_hash ?? m.corpus_fnv1a64 ?? null,
        m.pipeline ?? c.pipeline ?? 'full', c.telemetry ?? true, c.checksum ?? true,
        c.timer ?? 'native', c.scheduler_work ?? 0, policy, c.cpus ?? '', c.numa ?? -1,
        policy === 'none' ? [] : (m.workers || []).map(worker => worker.cpu_id ?? null),
        Boolean(c.profile), Boolean(c.sweep),
    ]);
}

function summarize(records) {
    const valid = records.filter(r => !r.config.profile && !r.config.sweep
        && r.metrics.cpu_us_per_frame > 0
        && (affinityPolicy(r.config) === 'none'
            || (r.metrics.workers?.length === r.config.workers
                && r.metrics.workers.every(worker => worker.pinned))));
    const key = valid.length ? comparisonKey(valid[0]) : null;
    const comparable = valid.filter(record => comparisonKey(record) === key);
    const groups = new Map();
    for (const record of comparable) {
        if (!groups.has(record.engine)) groups.set(record.engine, []);
        groups.get(record.engine).push(record.metrics.cpu_us_per_frame);
    }
    const medians = [...groups].map(([engine, values]) => ({engine, values, value: median(values)}));
    medians.sort((a, b) => a.value - b.value);
    return {medians, comparable, excluded: valid.length - comparable.length};
}

function render(records) {
    const rows = $('rows');
    const bars = $('bars');
    clear(rows);
    clear(bars);
    const cards = $('summary').querySelectorAll('strong');
    for (const card of cards) card.textContent = '—';
    if (!records.length) {
        const td = rows.insertRow().insertCell();
        td.colSpan = 13;
        td.textContent = 'Nenhuma medição ainda.';
        return;
    }
    for (const record of records) {
        const m = record.metrics;
        const row = rows.insertRow();
        const isScheduler = (m.pipeline ?? record.config.pipeline) === 'scheduler';
        const status = record.config.profile ? 'Profiling' : isScheduler ? 'Scheduler'
            : record.config.mode === 'throughput' ? 'Throughput'
            : record.config.pipeline && record.config.pipeline !== 'full' ? 'Diagnóstico'
            : record.sustainable ? 'Dentro do alvo' : 'Fora do alvo';
        cell(row, labels[record.engine] || record.engine);
        cell(row, fmt(record.calls, 0));
        cell(row, isScheduler ? '—' : maybe(m.cpu_us_per_frame));
        cell(row, fmt(m.cpu_percent_workers) + '%');
        cell(row, isScheduler ? '—' : maybe(m.fps, 0));
        cell(row, maybe(m.p99_ms));
        cell(row, maybe(m.p999_ms, 3));
        cell(row, maybe(m.queue_p99_ms));
        cell(row, maybe(m.service_p99_ms));
        cell(row, maybe(m.wake_p99_ms));
        cell(row, maybe(m.late, 0) + ' / ' + maybe(m.missing, 0));
        cell(row, maybe(m.batch_mean, 1));
        cell(row, status, record.sustainable ? 'ok' : status === 'Fora do alvo' ? 'warn' : '');
    }
    const {medians, comparable, excluded} = summarize(records);
    const capacityKey = record => comparisonKey({
        ...record, calls: null, config: {...record.config, seconds: null},
    });
    const observed = records[0].config.sweep
        ? records.filter(record => record.sustainable && capacityKey(record) === capacityKey(records[0]))
        : comparable.filter(record => record.sustainable);
    if (observed.length) cards[2].textContent = fmt(Math.max(...observed.map(record => record.calls)), 0) + ' chamadas';
    if (!medians.length) return;
    const first = comparable[0];
    const baseline = medians.find(group => group.engine === 'baseline');
    const lowest = medians[0];
    cards[0].textContent = fmt(lowest.value, 2) + ' µs';
    if (baseline) cards[1].textContent = fmt((lowest.value / baseline.value - 1) * 100, 2) + '%';
    const note = document.createElement('p');
    note.className = 'muted';
    note.textContent = 'Medianas descritivas · ' + first.calls + ' chamadas · '
        + environmentLabel(environment(first))
        + (excluded ? ' · ' + excluded + ' medições sob condições diferentes' : '')
        + '. A significância estatística fica em aberto.';
    bars.append(note);
    const max = medians.at(-1).value;
    for (const group of medians) {
        const row = document.createElement('div');
        row.className = 'barrow';
        const name = document.createElement('span');
        name.textContent = labels[group.engine] || group.engine;
        const bar = document.createElement('div');
        bar.className = 'bar';
        const fill = document.createElement('i');
        fill.style.width = (100 * group.value / max) + '%';
        bar.append(fill);
        const value = document.createElement('span');
        value.textContent = fmt(group.value, 2) + ' µs';
        value.title = group.values.length + ' medição(ões)';
        row.append(name, bar, value);
        bars.append(row);
    }
}

let historyRecords = [];

function historySelection(records) {
    const selected = $('history-environment').value;
    return records.filter(record => record.config && record.metrics && record.engine
        && (!selected || environment(record) === selected));
}

function renderHistory() {
    const body = $('history');
    clear(body);
    const records = historySelection(historyRecords).slice(0, 50);
    for (const record of records) {
        const row = body.insertRow();
        cell(row, new Date(record.timestamp).toLocaleString('pt-BR'));
        cell(row, environmentLabel(environment(record)));
        cell(row, labels[record.engine] || record.engine);
        cell(row, record.calls + ' / ' + record.config.workers);
        cell(row, record.config.mode);
        cell(row, record.metrics.pipeline === 'scheduler' ? '—' : maybe(record.metrics.cpu_us_per_frame));
        cell(row, maybe(record.metrics.p99_ms));
    }
    if (!records.length) {
        const td = body.insertRow().insertCell();
        td.colSpan = 7;
        td.textContent = 'Sem medições para este ambiente.';
    }
}

async function history() {
    try {
        historyRecords = await api('/api/history');
        const filter = $('history-environment');
        const previous = filter.value;
        const environments = [...new Set(historyRecords.map(environment))].sort();
        clear(filter);
        for (const [id, label] of [['', 'Todos os ambientes'], ...environments.map(id => [id, environmentLabel(id)])]) {
            const option = document.createElement('option');
            option.value = id;
            option.textContent = label;
            filter.append(option);
        }
        if (environments.includes(previous)) filter.value = previous;
        renderHistory();
    } catch (error) {
        console.error(error);
    }
}
$('history-environment').onchange = renderHistory;
$('reload').onclick = history;
async function poll(){try{let s=await api('/api/state');text('status',s.status);text('runbadge',s.pausing?'PAUSANDO':s.running?'RUNNING':'IDLE');$('runbadge').classList.toggle('good',s.running);$('start').disabled=s.running||!machine?.build_ready;$('stop').disabled=!s.running;text('current',s.current?`${s.current.preset} · ${labels[s.current.engine]} · ${s.current.calls} chamadas · repetição ${s.current.repeat}`:'Nenhum teste ativo');if(s.error)text('formerror',s.error);let key=JSON.stringify(s.current);if(s.current&&key!==lastKey){points=[];lastElapsed=-1;lastKey=key}let p=s.progress;if(p.elapsed!==undefined){if(p.elapsed!==lastElapsed){points.push({x:p.elapsed,y:p.fps});if(points.length>1000)points.shift();lastElapsed=p.elapsed;draw()}text('fps',fmt(p.fps,0));text('frames',fmt(p.frames,0));text('packets',fmt(p.packets,0));text('late',fmt(p.late,0));$('progress').style.width=Math.min(100,100*p.elapsed/(Number(s.current?.seconds||form.seconds.value)+Number(s.current?.warmup??form.warmup.value)))+'%'}else if(s.running){for(let id of ['fps','frames','packets','late'])text(id,'—');$('progress').style.width='0%';draw()}if(!s.running&&s.results.length)$('progress').style.width='100%';let resKey=s.results.map(x=>x.id).join(',');if(resKey!==lastResultsKey){lastResultsKey=resKey;renderRuns(s.results);history()}text('logs',s.log.join('\n')||'Pronto.');renderQueue(s);if(s.micro?.length&&JSON.stringify(s.micro)!==lastMicro){lastMicro=JSON.stringify(s.micro);showMicro(s.micro)}}catch(e){text('status','Servidor desconectado');text('formerror',e.message)}}
function renderTopology(info) {
    const node = $('topology');
    clear(node);
    if (!info.cpus?.length) {
        node.textContent = 'Topologia detalhada indisponível.';
        return;
    }
    const overview = document.createElement('p');
    overview.textContent = [
        info.microarchitecture,
        info.physical_cores != null ? info.physical_cores + ' núcleos físicos visíveis' : null,
        info.logical_cpus + ' processadores lógicos',
        info.smt_visible ? 'Irmãos SMT disponíveis' : null,
        info.numa_nodes ? info.numa_nodes + ' nó(s) NUMA' : null,
        info.processor_groups ? info.processor_groups + ' grupo(s)' : null,
    ].filter(Boolean).join(' · ');
    node.append(overview);
    const table = document.createElement('table');
    const header = table.createTHead().insertRow();
    for (const title of ['Núcleo', 'CPUs lógicas', 'Grupo', 'Nó NUMA', 'Classe']) {
        const th = document.createElement('th');
        th.textContent = title;
        header.append(th);
    }
    const cores = new Map();
    for (const cpu of info.cpus) {
        const id = cpu.core < 0 ? 'unknown:' + cpu.id : cpu.core;
        if (!cores.has(id)) cores.set(id, []);
        cores.get(id).push(cpu);
    }
    const body = table.createTBody();
    for (const cpus of cores.values()) {
        const row = body.insertRow();
        const first = cpus[0];
        cell(row, first.core < 0 ? '—' : first.core);
        cell(row, cpus.map(cpu => cpu.id).join(', '));
        cell(row, [...new Set(cpus.map(cpu => cpu.group))].join(', '));
        cell(row, [...new Set(cpus.filter(cpu => cpu.numa_node >= 0).map(cpu => cpu.numa_node))].join(', ') || '—');
        cell(row, {performance: 'Desempenho', efficiency: 'Eficiência'}[first.kind] || '—');
    }
    const wrap = document.createElement('div');
    wrap.className = 'tablewrap';
    wrap.append(table);
    node.append(wrap);
    const l3 = info.caches?.filter(cache => cache.level === 3) || [];
    for (const cache of l3) {
        const line = document.createElement('p');
        line.textContent = 'L3 · ' + fmt(cache.bytes / 1048576, 1) + ' MiB · CPUs ' + cache.shared_cpus.join(', ');
        node.append(line);
    }
}

(async () => {
    try {
        machine = await api('/api/info');
        text('machine', (machine.model_name || machine.cpu) + ' · ' + machine.logical_cpus
            + ' CPUs lógicas · AVX2 ' + (machine.avx2 ? 'sim' : 'não')
            + ' · validação: ' + machine.validation.status);
        text('platform', machine.os?.split('-')[0] || 'LOCAL');
        text('version', machine.version ? 'v' + machine.version : 'v0.4');
        text('ready', machine.build_ready ? 'ENGINE READY' : 'BUILD NECESSÁRIO');
        $('ready').classList.toggle('good', machine.build_ready);
        form.workers.max = Math.min(64, machine.logical_cpus);
        renderTopology(machine);
        buildNewEngines();
        updateEngineAvailability();
        await initPresets();
        const wavs = await api('/api/datasets');
        for (const name of wavs) {
            const option = document.createElement('option');
            option.textContent = name;
            option.value = name;
            $('wav').append(option);
        }
        if (!wavs.length) {
            const option = document.createElement('option');
            option.textContent = 'Coloque um WAV em datasets/ e recarregue';
            option.value = '';
            $('wav').append(option);
        }
    } catch (error) {
        text('formerror', error.message);
    }
    toggles();
    draw();
    await history();
    await poll();
    setInterval(poll, 700);
})();
let lastMicro='';function showMicro(a){let n=$('microresults');clear(n);let max=Math.max(...a.map(x=>x.ns_per_channel));for(let x of a){let row=document.createElement('div');row.className='barrow';let name=document.createElement('span');name.textContent=x.mode;let bar=document.createElement('div');bar.className='bar';let fill=document.createElement('i');fill.style.width=100*x.ns_per_channel/max+'%';bar.append(fill);let value=document.createElement('span');value.textContent=fmt(x.ns_per_channel,1)+' ns';row.append(name,bar,value);n.append(row)}}
$('micro').onclick=async()=>{let b=$('micro'),n=$('microresults');b.disabled=true;n.textContent='Medindo kernel...';try{showMicro(await post('/api/micro',{}))}catch(e){n.textContent=e.message}finally{b.disabled=false}};

function maybe(v,d=2){return v===undefined||v===null?'—':fmt(v,d)}
let catalog={presets:[],suites:[]},selected=new Set(),allResults=[],activeSuite=false;
function buildNewEngines() {
    const container = $('newengines');
    clear(container);
    const engines = new Set([...Object.keys(labels), ...machine.engines, ...machine.profiles, ...Object.keys(machine.research || {})]);
    for (const engine of engines) {
        if (['baseline', 'scalar', 'avx2-single', 'avx2-multi'].includes(engine)) continue;
        const label = document.createElement('label');
        label.className = 'check';
        const input = document.createElement('input');
        input.type = 'checkbox';
        input.name = 'engines';
        input.value = engine;
        const name = document.createElement('span');
        const research = machine.research?.[engine];
        name.textContent = research?.label || labels[engine] || engine;
        if (research) {
            labels[engine] = research.label;
            const status = document.createElement('small');
            const classification = research.classification === 'experimental' ? 'Experimental' : 'Controle';
            status.textContent = research.ready
                ? `${classification} · ${fmt(research.trace_frames, 0)} quadros no trace diferencial`
                : `${classification} · build validada indisponível`;
            name.append(status);
        }
        label.append(input, name);
        container.append(label);
    }
}
function updateEngineAvailability() {
    if (!machine) return;
    const available = form.profile.checked ? machine.profiles : machine.engines;
    for (const input of form.querySelectorAll('[name=engines]')) {
        const decoder = input.value.startsWith('decoder-batch-') || input.value.startsWith('postfilter-residual-avx2-');
        const schedulerOnly = form.pipeline.value === 'scheduler';
        const combined = input.value.startsWith('pulse-pairs-') && input.value.includes('-decoder-');
        const supportsPipeline = decoder
            ? form.direction.value !== 'encode' && form.pipeline.value === 'full'
            : (!schedulerOnly || !combined)
                && (!codecControl() || singleChannelEngines.has(input.value) || input.value.startsWith('baseline-'));
        input.disabled = !available?.includes(input.value) || !supportsPipeline;
        if (input.disabled) input.checked = false;
        input.title = !supportsPipeline ? (decoder ? 'Selecione decode ou bidirecional no pipeline completo'
            : schedulerOnly ? 'Selecione uma etapa que execute o codec' : 'Esta etapa exige uma engine compatível com canal único')
            : input.disabled ? 'Build ausente ou validação não aprovada' : '';
    }
}
function overrides(){let result={};for(let k of ['seconds','warmup','repeat','seed']){let el=$('suite-'+k);if(el.value!==''){if(!el.checkValidity())throw Error('Override inválido: '+k);result[k]=Number(el.value)}}return result}
function selectSuite(ids){selected=new Set(ids);renderPresets();updateEstimate()}
function applyPreset(preset) {
    const c = {
        pipeline: 'full', timer: 'native', scheduler_work: 0,
        telemetry: true, checksum: true, cpus: '',
        ...preset.config, affinity_policy: affinityPolicy(preset.config),
    };
    c.numa = c.numa >= 0 ? c.numa : '';
    for (const [key, value] of Object.entries(c)) {
        const element = form.elements.namedItem(key);
        if (!element || key === 'engines') continue;
        if (element.type === 'checkbox') element.checked = Boolean(value);
        else element.value = value;
    }
    toggles();
    for (const input of form.querySelectorAll('[name=engines]')) {
        input.checked = !input.disabled && c.engines.includes(input.value);
    }
    form.scrollIntoView({behavior: 'smooth', block: 'start'});
}
function presetStatus(preset) {
    const config = preset.config;
    const available = config.profile ? machine?.profiles : machine?.engines;
    const count = config.engines.filter(engine => available?.includes(engine)).length;
    const reason = config.workers > (machine?.logical_cpus || 1) ? 'CPU insuficiente'
        : preset.matched && count !== config.engines.length ? 'Builds do par indisponíveis' : '';
    return {reason, count: reason ? 0 : count};
}

function renderPresets() {
    const container = $('presetlist');
    clear(container);
    for (const preset of catalog.presets) {
        const c = preset.config;
        const {reason} = presetStatus(preset);
        const row = document.createElement('div');
        row.className = reason ? 'presetcard disabled' : 'presetcard';
        const input = document.createElement('input');
        input.type = 'checkbox';
        input.id = 'preset-' + preset.id;
        input.checked = selected.has(preset.id);
        input.disabled = Boolean(reason);
        input.onchange = () => {
            if (input.checked) selected.add(preset.id);
            else selected.delete(preset.id);
            updateEstimate();
        };
        const label = document.createElement('label');
        label.htmlFor = input.id;
        const title = document.createElement('strong');
        title.textContent = preset.name;
        const description = document.createElement('small');
        description.textContent = preset.description;
        const parameters = document.createElement('small');
        parameters.textContent = `${c.calls} calls · ${c.workers} worker(s) · ${c.seconds}s + ${c.warmup}s · ${c.repeat}x · batch ${c.batch}`;
        if (reason) parameters.textContent += ' · ' + reason;
        label.append(title, description, parameters);
        const edit = document.createElement('button');
        edit.type = 'button';
        edit.className = 'secondary';
        edit.textContent = 'Editar';
        edit.disabled = Boolean(reason);
        edit.onclick = () => applyPreset(preset);
        row.append(input, label, edit);
        container.append(row);
    }
}

function updateEstimate() {
    let seconds = 0;
    let runs = 0;
    let count = 0;
    let hasSweep = false;
    try {
        const overridesForSuite = overrides();
        for (const preset of catalog.presets) {
            if (!selected.has(preset.id)) continue;
            const {count: engines} = presetStatus(preset);
            if (!engines) continue;
            const c = {...preset.config, ...overridesForSuite};
            count++;
            runs += engines * c.repeat;
            seconds += engines * c.repeat * (c.seconds + c.warmup);
            hasSweep ||= c.sweep;
        }
        text('suitecount', `${count} presets selecionados`);
        text('suite-estimate', `${runs} execuções${hasSweep ? ' (mínimo; busca variável)' : ''} · ${fmt(seconds / 60, 1)} min de medição + warm-up`);
        $('runsuite').disabled = activeSuite || !machine?.build_ready || !runs;
        text('suiteerror', '');
    } catch (error) {
        $('runsuite').disabled = true;
        text('suiteerror', error.message);
    }
}
async function initPresets(){catalog=await api('/api/presets');let n=$('suitebuttons');for(let suite of catalog.suites){let b=document.createElement('button');b.type='button';b.className='secondary small';b.textContent=suite.name;b.onclick=()=>{for(let x of n.querySelectorAll('button'))x.classList.remove('active');b.classList.add('active');selectSuite(suite.ids)};n.append(b)}for(let [name,ids] of [['Todos',catalog.presets.map(p=>p.id)],['Limpar',[]]]){let b=document.createElement('button');b.type='button';b.className='secondary small';b.textContent=name;b.onclick=()=>selectSuite(ids);n.append(b)}for(let k of ['seconds','warmup','repeat','seed'])$('suite-'+k).oninput=updateEstimate;selectSuite(catalog.suites[0].ids)}
$('runsuite').onclick=async()=>{try{text('suiteerror','');let r=await post('/api/suite',{ids:[...selected],overrides:overrides(),micro:$('suite-micro').checked});activeSuite=true;lastResultsKey='';updateEstimate();if(r.skipped?.length)text('suiteerror','Alguns backends ou presets foram ignorados: '+r.skipped.join(' | '));await poll()}catch(e){text('suiteerror',e.message)}};
let suiteControlBusy = false;

async function controlSuite(action) {
    if (suiteControlBusy) return;
    suiteControlBusy = true;
    for (const id of ['pausesuite', 'resumesuite', 'stopsuite']) $(id).disabled = true;
    text('suiteerror', '');
    try {
        await post('/api/' + action, {});
        if (action === 'resume') {
            points = [];
            lastElapsed = -1;
            lastKey = '';
        }
    } catch (error) {
        text('suiteerror', error.message);
    } finally {
        suiteControlBusy = false;
        await poll();
    }
}
$('pausesuite').onclick = () => controlSuite('pause');
$('resumesuite').onclick = () => controlSuite('resume');
$('stopsuite').onclick = () => controlSuite('cancel');

function renderQueue(state) {
    const running = Boolean(state.running);
    const pausing = Boolean(state.pausing);
    const canResume = Boolean(state.can_resume) && !running;
    activeSuite = running;
    $('pausesuite').disabled = suiteControlBusy || !running || pausing;
    $('resumesuite').disabled = suiteControlBusy || !canResume;
    $('stopsuite').disabled = suiteControlBusy || !running;
    $('micro').disabled = running;
    const pauseStatus = $('suite-pause-status');
    pauseStatus.hidden = !pausing && !canResume;
    pauseStatus.textContent = pausing
        ? 'Pausa solicitada. Aguardando a medição atual ou a busca de capacidade da engine em execução.'
        : canResume ? 'Há medições pendentes na última bateria deste ambiente.' : '';

    const node = $('queue');
    clear(node);
    const tasks = state.tasks || [];
    const done = tasks.filter(task => ['done', 'error', 'cancelled'].includes(task.status)).length;
    $('suiteprogress').style.width = (tasks.length ? 100 * done / tasks.length : 0) + '%';
    const labels = {
        pending: 'aguardando', running: 'rodando', done: 'concluído',
        error: 'erro', cancelled: 'cancelado', paused: 'pausado',
    };
    for (const task of tasks) {
        const item = document.createElement('span');
        item.className = task.status;
        item.textContent = task.name + ' · ' + (labels[task.status] || task.status);
        if (task.error) item.title = task.error;
        node.append(item);
    }

    const valid = catalog.presets.some(preset => selected.has(preset.id) && presetStatus(preset).count > 0);
    const overridesValid = ['seconds', 'warmup', 'repeat', 'seed'].every(key => $('suite-' + key).checkValidity());
    $('runsuite').disabled = activeSuite || !machine?.build_ready || !valid || !overridesValid;
}
function updateSelect(el,items){let old=el.value;clear(el);if(!items.length){let o=document.createElement('option');o.value='';o.textContent='Sem resultados';el.append(o);return}for(let [id,title] of items){let o=document.createElement('option');o.value=id;o.textContent=title;el.append(o)}if(items.some(x=>x[0]===old))el.value=old;else el.value=items.at(-1)[0]}
function runKey(record) {
    return String(record.run_id ?? record.id);
}

function renderRuns(records) {
    allResults = records;
    const byRun = new Map();
    for (const record of records) {
        const key = runKey(record);
        if (!byRun.has(key)) byRun.set(key, []);
        byRun.get(key).push(record);
    }
    updateSelect($('result-run'), [...byRun].map(([id, [record]]) => {
        const config = record.config;
        const stage = record.metrics.pipeline ?? config.pipeline ?? 'full';
        const title = [
            record.preset_name || 'Manual',
            environmentLabel(environment(record)),
            record.version ? 'v' + record.version : null,
            config.profile ? 'Profiling' : pipelineLabels[stage] || stage,
            config.sweep ? 'Carga variável' : record.calls + ' chamadas',
        ].filter(Boolean).join(' · ');
        return [id, title];
    }));
    const showRecord = record => [
        record.id,
        (record.preset_name || 'Manual') + ' · ' + (labels[record.engine] || record.engine)
            + ' · ' + record.calls + ' chamadas · repetição ' + record.repeat,
    ];
    updateSelect($('detail-run'), records.map(showRecord));
    updateSelect($('profile-run'), records.filter(record => record.metrics.profile?.length).map(showRecord));
    renderSelected();
    renderDetails();
    renderProfile();
    renderSuiteSummary(byRun);
}

function renderSelected() {
    render(allResults.filter(record => runKey(record) === $('result-run').value));
}
$('result-run').onchange = renderSelected;
function renderSuiteSummary(byRun) {
    const node = $('suite-summary');
    clear(node);
    if (!byRun.size) return;
    const title = document.createElement('h3');
    title.textContent = 'Medianas observadas por execução';
    node.append(title);
    const table = document.createElement('table');
    const header = table.createTHead().insertRow();
    for (const title of ['Preset', 'Baseline µs', 'Candidato com menor mediana', 'CPU µs', 'Variação vs. base', 'N', 'Faixa µs']) {
        const th = document.createElement('th');
        th.textContent = title;
        header.append(th);
    }
    const body = table.createTBody();
    for (const records of byRun.values()) {
        const row = body.insertRow();
        const first = records[0];
        cell(row, first.preset_name || 'Manual');
        if (first.config.profile || first.config.sweep) {
            cell(row, first.config.profile ? 'Profiling' : 'Busca de capacidade');
            for (let i = 0; i < 5; ++i) cell(row, '—');
            continue;
        }
        const {medians} = summarize(records);
        const baseline = medians.find(group => group.engine === 'baseline');
        const candidate = medians.find(group => group.engine !== 'baseline');
        const change = baseline && candidate ? (candidate.value / baseline.value - 1) * 100 : null;
        cell(row, maybe(baseline?.value));
        cell(row, candidate ? labels[candidate.engine] || candidate.engine : '—');
        cell(row, maybe(candidate?.value));
        cell(row, change === null ? '—' : fmt(change, 2) + '%');
        cell(row, candidate?.values.length ?? '—');
        cell(row, candidate ? fmt(Math.min(...candidate.values), 2) + ' – ' + fmt(Math.max(...candidate.values), 2) : '—');
    }
    node.append(table);
}
function renderDetails() {
    const record = allResults.find(item => item.id === $('detail-run').value);
    const node = $('detail-results');
    clear(node);
    workerBars(record);
    if (!record) return;
    const m = record.metrics;
    const stage = m.pipeline ?? record.config.pipeline ?? 'full';
    const withUnit = (v, unit, precision = 2) => v == null ? '—' : fmt(v, precision) + ' ' + unit;
    const details = [
        ['Pipeline', pipelineLabels[stage] || stage],
        ['Janela medida', withUnit(m.measurement_wall_seconds, 's', 3)],
        ['Pacotes esperados', maybe(m.expected_packets, 0)],
        ['Pacotes processados', maybe(m.packets, 0)],
        ['Pacotes no drain', maybe(m.drain_packets, 0)],
        ['Pacotes atrasados', maybe(m.late, 0)],
        ['Frames faltantes', maybe(m.missing_frames, 0)],
        ['P99,9', withUnit(m.p999_ms, 'ms', 3)],
        ['Fila P99', withUnit(m.queue_p99_ms, 'ms')],
        ['Serviço P99', withUnit(m.service_p99_ms, 'ms')],
        ['Timer P99', withUnit(m.wake_p99_ms, 'ms')],
        ['Latência máxima', withUnit(m.max_ms, 'ms')],
    ];
    if (stage === 'scheduler') {
        details.push(['Frames simulados', maybe(m.simulated_frames, 0)], ['Frames simulados/s', maybe(m.simulated_fps, 0)]);
    }
    const grid = document.createElement('div');
    grid.className = 'detail-grid';
    for (const [label, value] of details) {
        const item = document.createElement('div');
        const name = document.createElement('small');
        const content = document.createElement('strong');
        name.textContent = label;
        content.textContent = value;
        item.append(name, content);
        grid.append(item);
    }
    node.append(grid);
    if (!m.batch_hist) return;
    const total = m.batch_hist.reduce((sum, count) => sum + count, 0);
    for (let size = 1; size < m.batch_hist.length; ++size) {
        if (!m.batch_hist[size]) continue;
        const row = document.createElement('div');
        row.className = 'barrow';
        const label = document.createElement('span');
        label.textContent = 'Batch ' + size;
        const bar = document.createElement('div');
        bar.className = 'bar';
        const fill = document.createElement('i');
        const share = 100 * m.batch_hist[size] / total;
        fill.style.width = share + '%';
        bar.append(fill);
        const value = document.createElement('span');
        value.textContent = fmt(share, 1) + '%';
        row.append(label, bar, value);
        node.append(row);
    }
}
$('detail-run').onchange = renderDetails;

function renderProfile() {
    const record = allResults.find(item => item.id === $('profile-run').value);
    const node = $('profile-results');
    clear(node);
    if (!record) {
        node.textContent = 'Execute o preset Profiling interno.';
        return;
    }
    const data = [...record.metrics.profile].sort((a, b) => b.ns - a.ns);
    const total = data.reduce((sum, item) => sum + item.ns, 0);
    const table = document.createElement('table');
    table.className = 'profile-table';
    const header = table.createTHead().insertRow();
    for (const title of ['Função / etapa', 'Exclusivo (ms)', 'Inclusivo (ms)', '% exclusivo medido', 'Invocações', 'ns exclusivos/invocação']) {
        const th = document.createElement('th');
        th.textContent = title;
        header.append(th);
    }
    const body = table.createTBody();
    for (const item of data) {
        const row = body.insertRow();
        cell(row, item.name);
        cell(row, fmt(item.ns / 1e6, 2));
        cell(row, item.inclusive_ns == null ? '—' : fmt(item.inclusive_ns / 1e6, 2));
        cell(row, fmt(100 * item.ns / Math.max(total, 1), 2) + '%');
        cell(row, fmt(item.calls, 0));
        cell(row, fmt(item.ns / Math.max(1, item.calls), 1));
    }
    const wrap = document.createElement('div');
    wrap.className = 'tablewrap';
    wrap.append(table);
    node.append(wrap);
}
$('profile-run').onchange = renderProfile;

$('load-history').onclick = async () => {
    try {
        const records = await api('/api/export.json');
        renderRuns(historySelection(records).reverse());
    } catch (error) {
        text('formerror', error.message);
    }
};
