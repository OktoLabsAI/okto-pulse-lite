from hashlib import sha256
import json, os, sqlite3
from pathlib import Path
from contextlib import closing
from urllib.request import ProxyHandler, build_opener
from unittest.mock import patch

import verify_lite_board_settings_runtime as harness
from smoke_lite_wheel import port, verify_registry
from verify_lite_wheel import verify_installed_wheel
from replay_lite_gate_reviews import write

root=Path.cwd()
lab=Path(os.environ['PULSE_R5_KG_LAB'])
python=Path(os.environ['PULSE_R5_KG_RUNTIME']).resolve(strict=True)
release=json.loads((root/'inventory/r5-stage-creation-visual-pair.json').read_bytes())
wheel=root/release['lite_wheel']['path']
assert sha256(wheel.read_bytes()).hexdigest()==release['lite_wheel']['sha256']
package=verify_installed_wheel(wheel,root,python)
work=(lab/'installed').resolve()
assert not work.is_relative_to(root)
work.mkdir()
for name in ('API_KEY','OKTO_PULSE_DATA_HOME','OKTO_PULSE_DATA_DIR','MCP_TRACE_ENABLED','MCP_TRACE_DIR'):
    os.environ.pop(name,None)
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
api_port, mcp_port=port(),port()
while api_port==mcp_port:
    mcp_port=port()
opener=build_opener(ProxyHandler({}))
origin=f'http://127.0.0.1:{api_port}'
with patch.object(harness,'port',side_effect=(api_port,mcp_port)), harness.serve(python,work,1) as (api,url):
    boards=api('GET','/boards')
    board,=(item for item in boards if item['name']=='My Board')
    board_id=board['id']
    with opener.open(f'{origin}/api/v1/kg/health?board_id={board_id}',timeout=60) as response:
        health_status=response.status
        health=json.load(response)
    with opener.open(origin+'/openapi.json',timeout=30) as response:
        openapi=json.load(response)
    with opener.open(origin+'/',timeout=30) as response:
        packaged_spa=b'Okto Pulse' in response.read()
    agent=api('POST','/agents',{'name':'KG Health replay'},expect=201)
    api('POST',f"/agents/{agent['agent']['id']}/boards/{board_id}",expect=201)
    with harness.mcp_session(url,agent['reveal_once_secret']) as mcp:
        registry={'tools':mcp.rpc('tools/list',{})['tools'],'resources':mcp.rpc('resources/list',{})['resources']}
    verify_registry(registry)
    observation={'health_status':health_status,
                 'digest_diagnostic':health['probe_diagnostics']['digest_layer_parity'],
                 'tools':len(registry['tools']),'resources':len(registry['resources']),
                 'openapi_operations':sum(key in {'get','put','post','delete','options','head','patch','trace'}
                                          for path in openapi['paths'].values() for key in path),
                 'packaged_spa':packaged_spa}
    assert health_status==200 and packaged_spa and observation['openapi_operations']==463, observation
    assert health['board_id']==board_id
store=(work/'lite-home/data/pulse.db').resolve(strict=True)
assert store.is_relative_to(work)
with closing(sqlite3.connect(store.as_uri()+'?mode=ro',uri=True)) as db:
    integrity=db.execute('PRAGMA integrity_check').fetchall()
    assert integrity==[('ok',)], integrity
write(lab/'installed-smoke.json',{'source_commit':release['lite_source_commit'],'wheel':release['lite_wheel'],
    'package':package,'original_stores_used':False,'sqlite_integrity':integrity[0][0],
    'observations':observation,'health_response':health})
print(json.dumps(observation),flush=True)