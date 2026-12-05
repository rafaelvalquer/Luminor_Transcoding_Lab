"""Dependency-free CSV (pt-BR and invariant) and numeric XLSX exports."""
import csv,io,json,zipfile,html,math
FIELDS=['timestamp','suite_id','preset','run_id','version','engine','calls','repeat','workers','mode','law','direction','audio','traffic','seed','warmup','seconds','ptime','batch','affinity','profile','fps','cpu_percent_workers','cpu_us_per_frame','equivalent_calls','p99_ms','max_ms','queue_p99_ms','service_p99_ms','wake_p99_ms','late','missing','batch_mean','batch_hist','latency_overflow','measurement_wall_seconds','cpu_seconds','mhz_before','mhz_after','sustainable']
FIELDS += ['environment','metrics_schema','pipeline','timer','affinity_policy','cpus','numa','telemetry','checksum',
           'encodes','decodes','frames','packets','expected_packets','missing_frames','drain_packets','admission_seconds',
           'p50_ms','p95_ms','p999_ms','simulated_frames','simulated_fps','scheduler_work','profile_functions',
           'qualification','trace_frames','build_sha256','decoder_batches','decoder_full_batches','decoder_cached_history_hits']
FIELDS += ['decoder_batch_hist','decoder_planned_batch_hist','decoder_simd_available','decoder_simd_batches',
           'decoder_scalar_batches','decoder_simd_frames','decoder_simd_min_width','decoder_simd_frame_share']
def rows(records):
 for r in records:
  c=r.get('config',{});m=r.get('metrics',{});v={**c,**m,**r};v['preset']=r.get('preset_name','Manual');v['version']=r.get('version','0.1');v['profile']=c.get('profile',False);v['profile_functions']=m.get('profile');v['mhz_before']=r.get('clock_before',{}).get('mean_mhz');v['mhz_after']=r.get('clock_after',{}).get('mean_mhz');yield [json.dumps(v[k],ensure_ascii=False,separators=(',',':')) if isinstance(v.get(k),(list,dict)) else v.get(k) for k in FIELDS]
def csv_bytes(records,br=True):
 b=io.StringIO();w=csv.writer(b,delimiter=';' if br else ',');w.writerow(FIELDS)
 for row in rows(records):w.writerow([str(x).replace('.',',') if br and isinstance(x,float) else x for x in row])
 return b.getvalue().encode('utf-8-sig')
def letters(i):
 s='';i+=1
 while i:i,j=divmod(i-1,26);s=chr(65+j)+s
 return s
def sheet(data):
 out=['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetData>']
 for j,row in enumerate(data,1):
  out.append(f'<row r="{j}">')
  for i,v in enumerate(row):
   if v is None:continue
   ref=letters(i)+str(j)
   if isinstance(v,bool):out.append(f'<c r="{ref}" t="b"><v>{int(v)}</v></c>')
   elif isinstance(v,(int,float)) and math.isfinite(v):out.append(f'<c r="{ref}"><v>{v}</v></c>')
   else:out.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{html.escape(str(v))}</t></is></c>')
  out.append('</row>')
 out.append('</sheetData></worksheet>');return ''.join(out)
def xlsx_bytes(records):
 profile=[['run_id','preset','engine','calls','repeat','function','exclusive_wall_ns','calls_function','mean_ns','inclusive_wall_ns']]
 for r in records:
  for p in r.get('metrics',{}).get('profile',[]):profile.append([r['run_id'],r.get('preset_name','Manual'),r['engine'],r['calls'],r.get('repeat'),p['name'],p['ns'],p['calls'],p['ns']/max(1,p['calls']),p.get('inclusive_ns')])
 bio=io.BytesIO(); ns='http://schemas.openxmlformats.org'; rel=ns+'/package/2006/relationships'; docrel=ns+'/officeDocument/2006/relationships'; main=ns+'/spreadsheetml/2006/main';
 with zipfile.ZipFile(bio,'w',zipfile.ZIP_DEFLATED) as z:
  z.writestr('[Content_Types].xml',f'<Types xmlns="{ns}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
  z.writestr('_rels/.rels',f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{docrel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
  z.writestr('xl/workbook.xml',f'<workbook xmlns="{main}" xmlns:r="{docrel}"><sheets><sheet name="Resultados" sheetId="1" r:id="rId1"/><sheet name="Profiling" sheetId="2" r:id="rId2"/></sheets></workbook>')
  z.writestr('xl/_rels/workbook.xml.rels',f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{docrel}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{docrel}/worksheet" Target="worksheets/sheet2.xml"/></Relationships>')
  z.writestr('xl/worksheets/sheet1.xml',sheet([FIELDS,*rows(records)]));z.writestr('xl/worksheets/sheet2.xml',sheet(profile))
 return bio.getvalue()
