"""Read-only mailbox access using provider-issued IMAP credentials."""
import ctypes
import imaplib
import re
import ssl
from contextlib import contextmanager

class Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.c_void_p)]

def protect(data, decrypt=False):
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.addressof(buffer))
    result = Blob()
    api = ctypes.windll.crypt32
    operation = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError('Windows could not access the mailbox credential')
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))

class MailboxError(Exception):
    pass

class Mailbox:
    def __init__(self, settings, password):
        self.settings = settings
        self.password = password

    def connect(self):
        client = imaplib.IMAP4_SSL(self.settings['host'], self.settings['port'],
                                   ssl_context=ssl.create_default_context(), timeout=15)
        try:
            client.login(self.settings['username'], self.password)
            return client
        except imaplib.IMAP4.abort:
            client.shutdown()
            raise
        except imaplib.IMAP4.error:
            client.shutdown()
            raise MailboxError("邮箱拒绝登录，请检查账号、第三方授权码及 IMAP 是否已开启。") from None

    @contextmanager
    def imap_connection(self):
        client = self.connect()
        try:
            yield client
        finally:
            self.close(client)

    @staticmethod
    def close(client):
        try:
            client.logout()
        except (OSError, imaplib.IMAP4.error):
            try:
                client.shutdown()
            except (OSError, imaplib.IMAP4.error):
                pass

    def select_folder(self, client, folder):
        folder = self.settings['sentFolder'] if folder == 'Sent' else folder
        status, _ = client.select('"'+folder.replace('\\','\\\\').replace('"','\\"')+'"', readonly=True)
        if status != 'OK':
            raise MailboxError('登录成功，但无法读取该文件夹。请检查已发送文件夹名称。')

    def verify(self):
        with self.imap_connection() as client:
            self.select_folder(client, 'INBOX')
            if not self.settings['sentFolder']:
                status, folders = client.list()
                if status == 'OK':
                    for line in folders:
                        match = re.match(rb'^\(([^)]*)\) "[^"]*" (.+)$', line or b'')
                        if match and any(flag in match[1].lower().split() for flag in (b'\\sent', b'\\sentitems')):
                            self.settings['sentFolder'] = match[2].strip(b'"').decode('ascii')
                            break
                self.settings['sentFolder'] = self.settings['sentFolder'] or 'Sent'
            self.select_folder(client, 'Sent')

    def read_email(self, uid, folder, limit):
        from email import policy
        from email.parser import BytesParser
        with self.imap_connection() as client:
            self.select_folder(client, folder)
            status, chunks = client.uid('fetch', uid, '(BODY.PEEK[])')
            if status != 'OK':
                raise RuntimeError('无法读取邮件正文')
            raw = b''.join(chunk[1] for chunk in chunks if isinstance(chunk, tuple))
            msg = BytesParser(policy=policy.default).parsebytes(raw)
            part = msg.get_body(preferencelist=('plain','html'))
            return {'body': part.get_content()[:limit] if part else ''}
