"""Corbeille (restaurer dans le dossier d’origine), réponse à son propre message, réponse depuis les indésirables."""
import os
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from mailclient.core.accounts import Account, Server  # noqa: E402
from mailclient.core.parser import Mail  # noqa: E402
from mailclient.ui.compose_window import reply_fields  # noqa: E402
from mailclient.ui.main_window import MainWindow  # noqa: E402

ME = Account('Camille', 'camille@example.com', Server('imap.example.com', 993), Server('smtp.example.com', 465))
FOLDERS = [('INBOX', 'Boîte de réception'), ('Factures', 'Factures'), ('Trash', 'Corbeille'), ('Junk', 'Spam')]


class Cache:
    def __init__(self):
        self.data = {('folders', ME.id): FOLDERS}

    def cache_get(self, kind, key, default=None):
        return self.data.get((kind, key), default)

    def cache_put(self, kind, key, value, account=None):
        self.data[(kind, key)] = value


def window(rows, folder):
    plans = []
    fake = SimpleNamespace(busy=False, database=Cache(), plans=plans, TRASH_MEMORY=MainWindow.TRASH_MEMORY,
                           selected_rows=lambda: rows, current_folder=lambda: folder,
                           row_account=lambda row: ME, mutate=lambda action, plan=None: plans.append(plan),
                           statusBar=lambda: SimpleNamespace(showMessage=lambda text: None))
    fake.is_special = lambda name, label, kind: MainWindow.is_special(fake, name, label, kind)
    fake.SPECIAL_WORDS = MainWindow.SPECIAL_WORDS
    return fake


def test_restore_puts_each_message_back_where_it_was_deleted_from():
    deleted = [dict(account=ME.id, folder='Factures', uid='1', message_id='<a@x>'),
               dict(account=ME.id, folder='INBOX', uid='2', message_id='<b@x>')]
    fake = window(deleted, ('Trash', 'Corbeille'))
    MainWindow.remember_trash_origin(fake, ME, deleted)
    in_trash = [dict(row, folder='Trash', uid=str(10 + i)) for i, row in enumerate(deleted)]
    in_trash.append(dict(account=ME.id, folder='Trash', uid='12', message_id='<inconnu@x>'))  # Supprimé ailleurs.
    fake.selected_rows = lambda: in_trash
    MainWindow.restore_from_trash(fake)
    [plan] = fake.plans
    targets = {target: [row['uid'] for row in rows] for _, rows, step, target in plan if step == 'move'}
    assert targets == {'Factures': ['10'], 'INBOX': ['11', '12']}


def test_restore_is_only_offered_in_the_trash():
    fake = window([dict(account=ME.id, folder='INBOX', uid='1', message_id='<a@x>')], ('INBOX', 'Boîte de réception'))
    MainWindow.restore_from_trash(fake)
    assert fake.plans == []


def test_replying_to_your_own_sent_message_goes_to_its_recipients():
    mail = Mail('Camille <camille@example.com>', 'Léa <lea@example.com>, camille@example.com', 'Devis', 'Mon, 1 Jan 2026 10:00:00 +0000')
    mail.text = 'Bonjour'
    fields = reply_fields(mail, ME, 'reply')
    assert 'lea@example.com' in fields['to'] and 'camille@example.com' not in fields['to']
    other = Mail('Léa <lea@example.com>', 'camille@example.com', 'Devis', '')
    other.text = 'Salut'
    assert 'lea@example.com' in reply_fields(other, ME, 'reply')['to']


def test_junk_messages_are_recognised_for_the_reply_warning():
    fake = window([], None)
    assert MainWindow.row_is_junk(fake, dict(account=ME.id, folder='Junk'))
    assert not MainWindow.row_is_junk(fake, dict(account=ME.id, folder='Trash'))


def test_replying_from_a_separate_window_to_junk_asks_first(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    import mailclient.ui.main_window as main_window
    asked, opened = [], []
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: asked.append(args[1]) or QMessageBox.Cancel)
    monkeypatch.setattr(main_window, 'ComposeWindow', lambda *args, **kwargs: opened.append(args) or type('Compose', (), {'show': lambda self: None})())
    fake = SimpleNamespace(accounts=[ME], composers=set(), service=None, offline=SimpleNamespace(isChecked=lambda: False),
                           confirm_junk_reply=MainWindow.confirm_junk_reply,
                           statusBar=lambda: SimpleNamespace(showMessage=lambda text: None))
    mail = Mail('Spam <spam@example.com>', 'camille@example.com', 'Gagnant !', '')
    mail.text = 'Cliquez'
    MainWindow.compose_from(fake, mail, ME, 'reply', junk=True)
    assert asked == ['Message indésirable'] and opened == []  # Annulé : aucune rédaction ouverte.
    MainWindow.compose_from(fake, mail, ME, 'forward', junk=True)  # Transférer (pour signaler) : sans question.
    MainWindow.compose_from(fake, mail, ME, 'reply', junk=False)
    assert len(asked) == 1 and len(opened) == 2
