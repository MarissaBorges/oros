import base64
from backend.integrations.newsletters import extract_newsletter


def test_safe_extraction_sender_advertising_and_dedup():
    html='<script>bad()</script><a href="https://example.org/story">A real technology headline today</a><a href="https://example.org/story">A real technology headline today</a><a href="https://ad.example.org">Publicidade patrocinado exemplo</a><a href="javascript:bad()">Malicious destination headline</a>'
    message={'id':'newsletter1','payload':{'mimeType':'text/html','headers':[{'name':'From','value':'News <news@example.org>'}],'body':{'data':base64.urlsafe_b64encode(html.encode()).decode()}}}
    items=extract_newsletter(message,sender='news@example.org',source='The News')
    assert len(items)==1 and items[0].newsletter_id=='newsletter1' and items[0].published_at is None
    assert not extract_newsletter(message,sender='fake@example.org',source='The News')


def test_curation_duplicates_and_diversity():
    from backend.integrations.newsletters import curate
    from backend.contracts.integrations import NewsItem
    items=[NewsItem(id='a',title='Linux agent release today',source='one',url='https://example.org/a'),NewsItem(id='b',title='Linux agent release today',source='two',url='https://example.org/b'),NewsItem(id='c',title='Different security news',source='two',url='https://example.org/c')]
    selected=curate(items,topics=['Linux'],limit=5)
    assert len(selected)==2 and selected[0].relevance is not None


def test_newsletter_cache_reuses_authorized_gmail_reads():
    from types import SimpleNamespace
    from backend.integrations.newsletters import collect_newsletters
    calls=[]
    class Gmail:
        google=SimpleNamespace(token_store=SimpleNamespace(credential_id='cache-fixture'))
        def search(self,*a,**kw): calls.append('search'); return {'messages':[{'id':'one'}]}
        def read(self,*a,**kw): calls.append('read'); return {'id':'one','payload':{'headers':[{'name':'from','value':'news@example.org'}]}}
    collect_newsletters(Gmail(),{'The News':'news@example.org'})
    collect_newsletters(Gmail(),{'The News':'news@example.org'})
    assert calls==['search','read']


def test_summary_extracted_only_from_adjacent_publisher_paragraph():
    html='<h2><a href="https://example.org/story">Technology headline fixture</a></h2><p>Publisher summary fixture.</p>'
    message={'id':'summary','payload':{'mimeType':'text/html','headers':[{'name':'from','value':'news@example.org'}],'body':{'data':base64.urlsafe_b64encode(html.encode()).decode()}}}
    items=extract_newsletter(message,sender='news@example.org',source='The News')
    assert items[0].summary=='Publisher summary fixture.'
