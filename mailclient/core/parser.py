"""Décodage des métadonnées MIME et noms de dossiers IMAP."""
import base64
import re
from email import policy
from email.parser import BytesParser
from email.header import decode_header
from dataclasses import dataclass, field
from pathlib import PureWindowsPath
import unicodedata

@dataclass
class Attachment:
    name: str
    content_type: str
    data: bytes
    cid: str = ''

@dataclass
class Mail:
    sender: str
    recipients: str
    subject: str
    date: str
    text: str = ''
    html: str = ''
    attachments: list[Attachment] = field(default_factory=list)
    cc: str = ''
    reply_to: str = ''
    message_id: str = ''
    references: str = ''
    list_unsubscribe: str = ''
    list_unsubscribe_post: str = ''

def safe_filename(name: str) -> str:
    """Neutralise chemins, caractères Windows interdits et noms réservés."""
    name = PureWindowsPath(name).name
    name = ''.join('_' if c in '<>:"/\\|?*' or unicodedata.category(c).startswith('C') else c for c in name)
    name = name.strip(' .')[:180].rstrip(' .') or 'piece-jointe'
    if name.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        name = '_' + name
    return name

def decode_body(part) -> str:
    data = part.get_payload(decode=True) or b''
    try:
        return data.decode(part.get_content_charset() or 'utf-8', errors='replace')
    except LookupError:
        return data.decode('utf-8', errors='replace')

def parse_message(raw: bytes) -> Mail:
    """Décode MIME, sans confondre un texte joint avec le corps du message."""
    message = BytesParser(policy=policy.default).parsebytes(raw)
    result = Mail(header_text(message, 'From'), header_text(message, 'To'),
                  header_text(message, 'Subject', '(Sans objet)'), header_text(message, 'Date'))
    plain, html = [], []
    def visit(part):
        filename = part.get_filename()
        cid = header_text(part, 'Content-ID').strip('<> \t\r\n')
        if filename or part.get_content_disposition() == 'attachment' or (cid and not part.is_multipart() and part.get_content_maintype() != 'text'):
            if part.get_content_type() == 'message/rfc822':
                payload = part.get_payload()
                data = b'\r\n'.join(p.as_bytes(policy=policy.SMTP) for p in payload) if isinstance(payload, list) else b''
            else:
                data = part.get_payload(decode=True) or b''
            result.attachments.append(Attachment(safe_filename(filename or ('message.eml' if part.get_content_type() == 'message/rfc822' else f'piece-jointe-{len(result.attachments)+1}')),
                                                 part.get_content_type(), data, cid))
        elif part.is_multipart():
            for child in part.iter_parts():
                visit(child)
        elif part.get_content_type() == 'text/plain':
            plain.append(decode_body(part))
        elif part.get_content_type() == 'text/html':
            html.append(decode_body(part))
        else:
            result.attachments.append(Attachment(f'piece-jointe-{len(result.attachments)+1}', part.get_content_type(), part.get_payload(decode=True) or b''))
    try:
        visit(message)
    except Exception:  # Structure MIME piégée : ce qui a été lu reste affiché.
        pass
    result.text, result.html = '\n\n'.join(plain), '\n'.join(html)
    result.cc = header_text(message, 'Cc')
    result.reply_to = header_text(message, 'Reply-To')
    result.message_id = header_text(message, 'Message-ID')
    result.references = header_text(message, 'References')
    result.list_unsubscribe = header_text(message, 'List-Unsubscribe')[:2000]
    result.list_unsubscribe_post = header_text(message, 'List-Unsubscribe-Post')[:200]
    return result

QUOTE_INTRO = re.compile(r'^(?:le |on |am ).{0,240}(?:a écrit|wrote|schrieb)\s*:?\s*$', re.IGNORECASE)

def snippet(mail: Mail, length: int = 160) -> str:
    """Extrait lisible : texte propre au message, sans citation, ligne d’introduction de citation ni signature."""
    import html as html_module
    text = mail.text
    if not text.strip() and mail.html:
        text = re.sub(r'<(style|script|head)[^>]*>.*?</\1>', ' ', mail.html, flags=re.S | re.I)
        text = re.sub(r'<(?:br|/p|/div|/li|/tr|/h\d)[^>]*>', '\n', text, flags=re.I)
        text = html_module.unescape(re.sub(r'<[^>]+>', ' ', text))
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in ('--', '-- ', '__') or QUOTE_INTRO.match(stripped):
            break
        if stripped and not stripped.startswith('>'):
            kept.append(stripped)
        if sum(len(item) for item in kept) > length * 2:
            break
    value = ' '.join(' '.join(kept).split())
    return value if len(value) <= length else value[:length - 1].rstrip() + '…'

def decode_header_value(value: str) -> str:
    result = []
    for part, encoding in decode_header(value):
        if isinstance(part, bytes):
            try:
                part = part.decode(encoding or 'ascii', errors='replace')
            except LookupError:
                part = part.decode('utf-8', errors='replace')
        result.append(part)
    return ''.join(result)

def decode_folder(value: str) -> str:
    def replace(match):
        token = match.group(1)
        if not token:
            return '&'
        try:
            return base64.b64decode(token.replace(',', '/') + '=' * (-len(token) % 4)).decode('utf-16-be')
        except (ValueError, UnicodeError):
            return match.group(0)
    return re.sub(r'&([^-]*)-', replace, value)

def metadata(raw: bytes) -> dict:
    """Ligne de la liste des messages ; un message illisible donne une ligne minimale au lieu de bloquer le dossier."""
    try:
        return _metadata(raw)
    except Exception:
        return {'sender': '', 'subject': '(Sans objet)', 'date': '', 'attachment': False, 'message_id': '',
                'in_reply_to': '', 'references': '', 'recipients': '', 'spam': False}


def _metadata(raw: bytes) -> dict:
    message = BytesParser(policy=policy.default).parsebytes(raw)
    try:
        attachment = any(p.get_content_disposition() == 'attachment' or p.get_filename() for p in message.walk())
    except Exception:
        attachment = False
    return {'sender': header_text(message, 'From'), 'subject': header_text(message, 'Subject', '(Sans objet)'),
            'date': header_text(message, 'Date'),
            'attachment': attachment,
            # Identifiants de fil : regroupement des conversations.
            'message_id': ' '.join(message_ids(message, 'Message-ID')[:1]),
            'in_reply_to': ' '.join(message_ids(message, 'In-Reply-To')[:1]),
            'references': ' '.join(message_ids(message, 'References')[-30:]),
            # Règles de tri : destinataires et marquage spam du serveur (absents des en-têtes de liste).
            'recipients': ', '.join(value for value in (header_text(message, 'To'), header_text(message, 'Cc')) if value)[:2000],
            'spam': server_spam(message)}

def header_text(message, name: str, default: str = '') -> str:
    """Valeur d’un en-tête ; s’il est malformé au point de faire échouer l’analyseur de Python (« From: :@[]<; »),
    sa valeur brute, débarrassée des caractères de contrôle. Un seul message piégé ne doit rien bloquer."""
    try:
        value = message.get(name)
        return default if value is None else str(value)
    except Exception:
        try:
            for key, raw in message.raw_items():
                if key.lower() == name.lower():
                    return ''.join(ch for ch in str(raw) if ch >= ' ' or ch == '\t').strip()[:2000]
        except Exception:
            pass
        return default

def server_spam(message) -> bool:
    """Marquage spam posé par le filtre du serveur (SpamAssassin, Rspamd…)."""
    flag = header_text(message, 'X-Spam-Flag').strip().lower()
    status = header_text(message, 'X-Spam-Status').strip().lower()
    simple = header_text(message, 'X-Spam').strip().lower()
    level = header_text(message, 'X-Spam-Level').strip()
    return flag == 'yes' or status.startswith('yes') or simple in ('yes', 'true') or level.count('*') >= 6

def message_ids(message, name: str) -> list[str]:
    """Identifiants <…> d’un en-tête, normalisés ; tolère les en-têtes mal formés."""
    try:
        value = str(message.get(name, '') or '')
    except Exception:
        return []
    return [match.lower() for match in re.findall(r'<[^<>\s]{1,250}>', value)]
