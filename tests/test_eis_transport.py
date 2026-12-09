"""One normal EIS request: slow responses, refusal, and local fallback."""
import io
from email.message import Message
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import eis
from test_eis_customer_quantity import form, NUMBER


class Response(io.BytesIO):
    def __init__(self,body,url=None):
        super().__init__(body)
        self.headers=Message()
        self.headers['Content-Type']='text/html'
        self.url=url or eis.notice_url(NUMBER)

    def geturl(self):return self.url


class TransportTests(unittest.TestCase):
    def test_form_encoding_declared_only_in_http_header(self):
        body=form([('Пример заказчика','1')]).decode('utf-8')
        body=body.replace('<meta charset="utf-8">','').encode('windows-1251')
        response=Response(body)
        response.headers.replace_header('Content-Type','text/html; charset=windows-1251')
        with patch('eis.build_opener') as opener:
            opener.return_value.open.return_value=response
            result=eis.fetch_notice(NUMBER)
        self.assertEqual(result.values['nmck'],'100')
        self.assertEqual(result.items[0].name,'Демонстрационная услуга')

    def test_online_html_without_notice_fields_explains_manual_import(self):
        with patch('eis.build_opener') as opener:
            opener.return_value.open.return_value=Response(b'<html><body>Unavailable</body></html>')
            with self.assertRaisesRegex(ValueError,'В ответе ЕИС нет полей.*Загрузить извещение HTML'):
                eis.fetch_notice(NUMBER)

    def test_slow_ordinary_form_still_loads(self):
        with patch('eis.build_opener') as opener, patch('eis.time.monotonic',side_effect=[0,21,21.1,21.2]):
            opener.return_value.open.return_value=Response(form([('Example','1')]))
            result=eis.fetch_notice(NUMBER)
            self.assertEqual(result.values['nmck'],'100')
            self.assertEqual(result.items[0].name,'Демонстрационная услуга')
            opener.return_value.open.assert_called_once()
            self.assertEqual(opener.return_value.open.call_args.kwargs['timeout'],45)

    def test_timeout_and_refusal_are_distinct_and_not_retried(self):
        for exc,msg in [(URLError(TimeoutError()),'не ответила'),*((HTTPError('',status,'',{},None),'ограничила') for status in (401,403,429))]:
            with self.subTest(exc=exc), patch('eis.build_opener') as opener:
                opener.return_value.open.side_effect=exc
                with self.assertRaisesRegex(ValueError,msg+'[^.]*\\. .*Загрузить извещение HTML'):
                    eis.fetch_notice(NUMBER)
                opener.return_value.open.assert_called_once()

    def test_challenge_document_is_not_a_notice(self):
        body='<html><title>Проверка браузера</title></html>'.encode()
        with patch('eis.build_opener') as opener:
            opener.return_value.open.return_value=Response(body)
            with self.assertRaisesRegex(ValueError,'ограничила'):eis.fetch_notice(NUMBER)
            opener.return_value.open.assert_called_once()

    def test_saved_html_matches_the_card_without_network(self):
        with tempfile.TemporaryDirectory() as folder, patch('eis.build_opener') as opener:
            path=Path(folder)/'notice.html';path.write_bytes(form([('Example','1')]))
            self.assertEqual(eis.load_notice(path,NUMBER).number,NUMBER)
            with self.assertRaisesRegex(ValueError,'не совпадает'):eis.load_notice(path,'1'*19)
            opener.assert_not_called()
