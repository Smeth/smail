"""Sauvegarde et restauration de ce qui n’existe que sur ce PC.

Les messages restent sur le serveur de messagerie (IMAP) : ils réapparaissent d’eux-mêmes sur un nouveau PC. La
sauvegarde contient tout le reste : comptes (sans mot de passe), préférences, signatures, règles et listes
d’expéditeurs, contacts, brouillons et copies envoyées gardés sur ce PC, envois programmés, messages reportés et
exceptions de certificat.

Fichier « .sirrobackup » (anciennement « .smailbackup », toujours accepté) : « SMAILBK1 », sel, puis les données compressées et chiffrées (Fernet : AES-128-CBC et
HMAC-SHA256) avec une clé dérivée du mot de passe par scrypt. Sans le mot de passe, le fichier est illisible ; un
fichier modifié est refusé. Les mots de passe des comptes et les jetons OAuth n’y figurent jamais : ils restent dans
le Gestionnaire d’identifiants de Windows et sont redemandés après une restauration.
"""
import base64
import json
import os
import zlib
from datetime import datetime, timezone
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from mailclient.core.accounts import Account
from mailclient.i18n import tr

MAGIC = b'SMAILBK1'
FORMAT = 1
SUFFIX = '.sirrobackup'
OLD_SUFFIX = '.smailbackup'  # Sauvegardes faites avant le renommage.
MIN_PASSWORD = 8
# Données propres à ce PC (le cache des messages, retéléchargeable, n’est pas sauvegardé).
KINDS = ('draft', 'sent-copy', 'outbox', 'filters', 'signature', 'contacts', 'snooze')
# Réglages liés à cette installation : jamais copiés d’un PC à l’autre.
LOCAL_SETTINGS = {'cache_encrypted', 'update_pending', 'last_backup', 'backup_reminded'}
# Préférences reprises d’une sauvegarde, avec leur type : rien d’autre n’est écrit dans les réglages.
SETTINGS = dict(theme=int, ui_style=int, ui_density=str, ui_accent=str, ui_custom_accent=str, ui_reduced_motion=bool,
                language=str, conversation_view=bool, mark_read_on_open=bool, undo_send_seconds=int, notifications=bool,
                close_to_tray=bool, sync_minutes=int, idle=bool, cache_limit=int, auto_update=bool, update_mode=str,
                backup_reminder=bool, collapsed_groups=list, spelling_words=list, reply_location=str,
                reader_dark_messages=bool)
MAX_SIZE = 256 * 1024 * 1024  # Données décompressées : au-delà, le fichier est refusé (bombe de décompression).


class BackupError(Exception):
    pass


def _key(password: str, salt: bytes) -> bytes:
    raw = Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(password.encode('utf-8'))
    return base64.urlsafe_b64encode(raw)


def export(db, password: str) -> bytes:
    """Contenu chiffré d’un fichier de sauvegarde."""
    from mailclient import __version__
    if len(password or '') < MIN_PASSWORD:
        raise BackupError(tr('Choisissez un mot de passe d’au moins {count} caractères.').format(count=MIN_PASSWORD))
    accounts = []
    for account in db.accounts():
        config = account.to_dict()
        accounts.append(config)
    payload = dict(format=FORMAT, version=__version__, created=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                   accounts=accounts,
                   settings={key: value for key, value in db.settings_items().items() if key not in LOCAL_SETTINGS},
                   pins=[list(pin) for pin in db.pins()],
                   cache=[dict(kind=kind, key=key, account=account, value=value)
                          for kind, key, account, value in db.cache_rows(KINDS)])
    data = zlib.compress(json.dumps(payload, ensure_ascii=False).encode('utf-8'), 9)
    salt = os.urandom(16)
    return MAGIC + salt + Fernet(_key(password, salt)).encrypt(data)


def read(data: bytes, password: str) -> dict:
    """Contenu d’une sauvegarde ; BackupError si le fichier n’en est pas une, est abîmé ou si le mot de passe est faux."""
    if not data.startswith(MAGIC) or len(data) < len(MAGIC) + 17:
        raise BackupError(tr('Ce fichier n’est pas une sauvegarde de Sirro Mail.'))
    salt, token = data[len(MAGIC):len(MAGIC) + 16], data[len(MAGIC) + 16:]
    try:
        inflater = zlib.decompressobj()
        raw = inflater.decompress(Fernet(_key(password or '', salt)).decrypt(token), MAX_SIZE)
        if inflater.unconsumed_tail:
            raise BackupError(tr('Sauvegarde illisible.'))
        payload = json.loads(raw.decode('utf-8'))
    except InvalidToken:
        raise BackupError(tr('Mot de passe incorrect, ou fichier de sauvegarde modifié.')) from None
    except (zlib.error, ValueError, UnicodeDecodeError):
        raise BackupError(tr('Sauvegarde illisible.')) from None
    if not isinstance(payload, dict) or payload.get('format') != FORMAT:
        raise BackupError(tr('Cette sauvegarde vient d’une version plus récente de Sirro Mail : mettez Sirro Mail à jour.'))
    return payload


def summary(payload: dict) -> dict:
    """Ce que contient une sauvegarde, pour la confirmation avant restauration."""
    counts = {}
    for entry in payload.get('cache', []):
        counts[entry.get('kind')] = counts.get(entry.get('kind'), 0) + 1
    return dict(created=payload.get('created', ''), version=payload.get('version', ''),
                accounts=[f"{item.get('name') or ''} <{item.get('email', '')}>".strip() for item in payload.get('accounts', [])],
                drafts=counts.get('draft', 0), sent=counts.get('sent-copy', 0), outbox=counts.get('outbox', 0))


def _setting_ok(key, value) -> bool:
    kind = SETTINGS.get(key)
    if key == 'ui_custom_accent' and value is None:
        return True
    if kind is int:
        return type(value) is int and 0 <= value <= 100_000
    if kind is None or isinstance(value, bool) != (kind is bool):
        return False
    if kind is list:
        return isinstance(value, list) and len(value) <= 10000 and all(isinstance(item, str) and len(item) <= 500 for item in value)
    return isinstance(value, kind) and (kind is not str or len(value) <= 200)


def _without_actions(value):
    """Brouillon ou envoi restauré, sans ce qui agirait sur le serveur à l’envoi : drapeau sur un message d’origine,
    suppression d’un brouillon du serveur. Une sauvegarde ne peut pas désigner des messages à modifier ou supprimer."""
    if isinstance(value, dict):
        value = {key: item for key, item in value.items() if key not in ('origin', 'server_draft')}
        if isinstance(value.get('state'), dict):
            value['state'] = _without_actions(value['state'])
    return value


def restore(db, payload: dict) -> list[Account]:
    """Ajoute les comptes de la sauvegarde et reprend leurs données locales. Renvoie les comptes restaurés : leur mot
    de passe ou leur connexion OAuth reste à saisir sur ce PC.

    Un compte déjà présent sur ce PC n’est mis à jour que si ses serveurs et son adresse sont identiques : sinon, le
    compte de la sauvegarde est ajouté à part (sans mot de passe) et le mot de passe enregistré ne part jamais vers un
    autre serveur. Les exceptions de certificat et les envois en attente ne sont repris que pour les comptes ajoutés."""
    existing = {account.id: account for account in db.accounts()}
    accounts, added, renamed = [], set(), {}
    for config in payload.get('accounts', []):
        try:
            account = Account.from_dict(config)
            current = existing.get(account.id)
            if current is not None and (current.email, current.imap, current.smtp, current.auth_method,
                                        current.oauth_client_id, current.oauth_tenant) != (
                    account.email, account.imap, account.smtp, account.auth_method, account.oauth_client_id, account.oauth_tenant):
                old = account.id
                account.id = str(uuid4())
                renamed[old] = account.id
            db.save(account)
        except (TypeError, ValueError, KeyError, AttributeError):
            continue  # Compte invalide : ignoré, les autres sont restaurés.
        accounts.append(account)
        if account.id not in existing:
            added.add(account.id)
    known = {account.id for account in db.accounts()}
    settings = payload.get('settings')
    for key, value in (settings.items() if isinstance(settings, dict) else ()):
        if _setting_ok(key, value):
            db.set_setting(key, value)
    for pin in payload.get('pins', []):
        if isinstance(pin, list) and len(pin) == 3 and all(isinstance(item, str) for item in pin):
            owner = renamed.get(pin[0], pin[0])
            if owner in added:
                db.trust(owner, pin[1], pin[2])
    for entry in payload.get('cache', []):
        if not isinstance(entry, dict) or entry.get('kind') not in KINDS or not isinstance(entry.get('key'), str) \
                or len(entry['key']) != 64:
            continue
        account = renamed.get(entry.get('account'), entry.get('account'))
        account = account if account in known else None
        if entry['kind'] == 'outbox' and account not in added:
            continue  # Un envoi en attente partirait tout seul, avec le mot de passe déjà enregistré sur ce PC.
        value = _without_actions(entry.get('value')) if entry['kind'] in ('draft', 'outbox') else entry.get('value')
        db.cache_put_hashed(entry['kind'], entry['key'], value, account)
    db.set_setting('last_backup', datetime.now(timezone.utc).isoformat(timespec='seconds'))
    return accounts


def reminder_due(db, days: int = 30) -> bool:
    """Rappel mensuel : des comptes existent et aucune sauvegarde (ni rappel) depuis `days` jours."""
    if not db.setting('backup_reminder', True) or not db.accounts():
        return False
    now = datetime.now(timezone.utc)
    for key in ('last_backup', 'backup_reminded'):
        value = db.setting(key)
        try:
            if value and (now - datetime.fromisoformat(value)).days < days:
                return False
        except (TypeError, ValueError):
            pass
    return True
