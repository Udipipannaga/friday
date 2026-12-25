import json
import httpx
import pytest
from friday import db, execution, providers
from friday.config import settings
from .test_workflows import submit


def mock(monkeypatch, fail):
    original = httpx.Client
    calls = []
    def handler(request):
        calls.append(str(request.url))
        if request.url.host == 'api.openai.com':
            return fail(request)
        assert str(request.url) == providers.LOCAL_FALLBACK_URL + '/api/chat'
        body = json.loads(request.content)
        assert body['model'] == 'qwen2.5:1.5b'
        assert body['options']['num_ctx'] == 2048
        assert sum(len(m['content']) for m in body['messages']) <= 4000
        assert 'authorization' not in request.headers
        return httpx.Response(200, text=json.dumps({'message': {'content': 'Local reply'},'done':True,'prompt_eval_count':3,'eval_count':2}))
    monkeypatch.setattr(httpx,'Client',lambda **kwargs:original(transport=httpx.MockTransport(handler)))
    return calls


def test_opt_in_connection_failure_or_missing_key(client, monkeypatch):
    monkeypatch.setattr(settings,'local_chat_fallback_enabled',True)
    def fail(request):
        raise httpx.ConnectError('fixture',request=request)
    calls=mock(monkeypatch,fail)
    job=submit(client,'chat')
    execution.run_job(job)
    detail=client.get('/api/jobs/'+job).json()
    assert detail['status']=='succeeded' and detail['local_fallback']
    assert detail['usage']['provider']=='ollama' and detail['usage']['model']=='qwen2.5:1.5b'
    assert len(calls)==2
    with db.Session() as s:
        cid=s.get(db.Job,job).conversation_id
    assert client.get('/api/conversations/'+cid).json()['messages'][-1]['text'].startswith(providers.LOCAL_FALLBACK_LABEL)
    monkeypatch.setattr(settings,'api_key','')
    assert client.get('/api/status').json()['chat_configured']
    assert not client.get('/api/status').json()['research_configured']
    job=submit(client,'chat')
    execution.run_job(job)
    assert client.get('/api/jobs/'+job).json()['status']=='succeeded'
    assert len(calls)==3


@pytest.mark.parametrize('case',['uncertain','partial','http','disabled'])
def test_no_fallback_when_request_may_have_been_sent(client,monkeypatch,case):
    monkeypatch.setattr(settings,'local_chat_fallback_enabled',case!='disabled')
    def fail(request):
        if case=='uncertain': raise httpx.ReadTimeout('fixture',request=request)
        if case=='disabled': raise httpx.ConnectError('fixture',request=request)
        if case=='http': return httpx.Response(429)
        return httpx.Response(200,text='data: '+json.dumps({'type':'response.output_text.delta','delta':'partial'}))
    calls=mock(monkeypatch,fail)
    job=submit(client,'chat')
    execution.run_job(job)
    detail=client.get('/api/jobs/'+job).json()
    assert detail['status']=='failed' and not detail['local_fallback']
    assert len(calls)==1


def test_recent_context_bounded():
    msgs=[{'role':'system','content':'safe'}, {'role':'assistant','content':'x'*10000}, {'role':'user','content':'hello'}]
    assert providers.fallback_messages(msgs)==[msgs[0],msgs[-1]]
    with pytest.raises(providers.ProviderError): providers.fallback_messages([msgs[0],{'role':'user','content':'x'*5000}])


def test_research_connection_failure_does_not_use_backup(client, monkeypatch):
    from friday import retrieval
    monkeypatch.setattr(settings,'local_chat_fallback_enabled',True)
    def fail(request):
        raise httpx.ConnectError('fixture',request=request)
    calls=mock(monkeypatch, fail)
    job=submit(client)
    execution.run_job(job, search=lambda q:['https://example.org/source'],
                      fetch=lambda u:retrieval.Page(u,'Fixture','Fixture source evidence'))
    detail=client.get('/api/jobs/'+job).json()
    assert detail['status']=='failed' and not detail['local_fallback']
    assert len(calls)==1
