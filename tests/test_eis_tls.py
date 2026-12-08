from types import SimpleNamespace
import ssl
import unittest
from unittest.mock import patch
from urllib.error import URLError
import eis
from app import Application

NUM='0'*19
class EISTLSTests(unittest.TestCase):
    def test_https_verifies_chain_and_hostname(self):
        handler=eis.eis_https_handler()
        self.assertEqual(handler._context.verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(handler._context.check_hostname)

    def test_windows_uses_per_connection_native_trust(self):
        from sys import modules
        context=ssl.create_default_context()
        with patch.object(eis.sys,'platform','win32'),patch.dict(modules,{'truststore':SimpleNamespace(SSLContext=lambda protocol: context)}):
            self.assertIs(eis.eis_https_handler()._context,context)

    def test_bad_certificate_is_not_a_timeout_and_is_not_retried(self):
        for ex in [ssl.SSLCertVerificationError('unknown CA'),URLError(ssl.SSLCertVerificationError('unknown CA'))]:
            with self.subTest(ex=ex),patch('eis.build_opener') as opener:
                opener.return_value.open.side_effect=ex
                with self.assertRaisesRegex(ValueError,'сертификат ЕИС'):eis.fetch_notice(NUM)
                opener.return_value.open.assert_called_once()

    def test_valid_dropped_notice_goes_to_review(self):
        target=SimpleNamespace(guard=lambda:True,contract=object(),firms={},root=None,v={'notice':SimpleNamespace(get=lambda:NUM)})
        from unittest.mock import Mock
        target.cancel_auto_eis=Mock();target.review_notice=Mock()
        record=eis.Notice(number=NUM)
        with patch('app.parse',side_effect=ValueError),patch('eis.load_notice',return_value=record):
            Application.load(target,'notice.html',allow_notice=True)
        target.review_notice.assert_called_once_with(record)
        target.cancel_auto_eis.assert_called_once()

    def test_wrong_dropped_notice_leaves_card_unchanged(self):
        target=SimpleNamespace(guard=lambda:True,contract=object(),firms={},root=None,v={'notice':SimpleNamespace(get=lambda:NUM)})
        from unittest.mock import Mock
        target.cancel_auto_eis=Mock();target.review_notice=Mock()
        with patch('app.parse',side_effect=ValueError),patch('eis.load_notice',return_value=eis.Notice(number='1'*19)),patch('app.messagebox.showerror') as error:
            Application.load(target,'notice.html',allow_notice=True)
        error.assert_called_once()
        target.review_notice.assert_not_called();target.cancel_auto_eis.assert_not_called()
