"""Captures d’écran pour la fiche du Microsoft Store (1920 × 1080), avec des données d’exemple uniquement.

  python tools/store_screenshots.py            -> dist/store/*.png     (fiche française)
  python tools/store_screenshots.py --lang en  -> dist/store/en/*.png  (fiche anglaise ; aussi es, tr)

Aucun compte réel, aucun réseau : serveur simulé, adresses fictives (example.com)."""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LANG = (sys.argv[sys.argv.index('--lang') + 1:] or ['fr'])[0] if '--lang' in sys.argv else 'fr'
assert LANG in ('fr', 'en', 'es', 'tr'), LANG
ENGLISH = LANG == 'en'
from mailclient import i18n  # noqa: E402
i18n.set_language(LANG)  # Avant l’interface, comme au lancement de Smail.

from mailclient.tests.test_ui import APP, process_until  # noqa: E402
i18n.install_qt_translations(APP)  # Dates et boutons standard de Qt dans la langue choisie, comme au lancement.
from mailclient.core.accounts import Account, Server  # noqa: E402
from mailclient.core.parser import Mail  # noqa: E402
from mailclient.core.service import MailService  # noqa: E402
from mailclient.core.tls_policy import TLSPolicy  # noqa: E402
from mailclient.storage.database import Database  # noqa: E402

NOW = datetime.now().astimezone()
NAMES = dict(fr='Camille Martin', en='Camille Miller', es='Camila Martín', tr='Ayşe Demir')
ME = Account(NAMES[LANG], 'camille@example.com', Server('mail.example.com', 993), Server('mail.example.com', 465))
MESSAGES = [
    ('9', 0, 'Léa Bernard <lea@example.com>', 'Réunion de lancement jeudi', 'Bonjour Camille, je te propose jeudi 10 h pour le lancement…', True, True),
    ('8', 0, 'Équipe Projet <projet@example.com>', 'Compte rendu du comité', 'Voici le compte rendu et les prochaines étapes.', True, False),
    ('7', 1, 'Thomas Petit <thomas@example.com>', 'Re: Devis cuisine', 'Merci pour le devis, c’est validé de notre côté.', False, True),
    ('6', 2, 'Banque Exemple <info@example.com>', 'Votre relevé de novembre', 'Votre relevé mensuel est disponible.', False, False),
    ('5', 4, 'Sophie Laurent <sophie@example.com>', 'Photos du week-end', 'Les photos sont en pièces jointes !', False, True),
    ('4', 12, 'Association Les Amis <contact@example.com>', 'Lettre d’information', 'Le programme des sorties de décembre.', False, False),
    ('3', 35, 'Marc Dubois <marc@example.com>', 'Facture octobre', 'Veuillez trouver la facture ci-jointe.', False, True),
]
if ENGLISH:
    MESSAGES = [
        ('9', 0, 'Leah Bennett <lea@example.com>', 'Kickoff meeting on Thursday', 'Hi Camille, how about Thursday at 10 for the kickoff…', True, True),
        ('8', 0, 'Project Team <projet@example.com>', 'Steering committee notes', 'Here are the notes and the next steps.', True, False),
        ('7', 1, 'Thomas Parker <thomas@example.com>', 'Re: Kitchen quote', 'Thanks for the quote, it’s approved on our side.', False, True),
        ('6', 2, 'Example Bank <info@example.com>', 'Your November statement', 'Your monthly statement is available.', False, False),
        ('5', 4, 'Sophie Lane <sophie@example.com>', 'Weekend photos', 'The photos are attached!', False, True),
        ('4', 12, 'Friends Club <contact@example.com>', 'Newsletter', 'The December outings program.', False, False),
        ('3', 35, 'Mark Douglas <marc@example.com>', 'October invoice', 'Please find the invoice attached.', False, True),
    ]
if LANG == 'es':
    MESSAGES = [
        ('9', 0, 'Lucía Fernández <lea@example.com>', 'Reunión de lanzamiento el jueves', 'Hola, Camila: te propongo el jueves a las 10 para el lanzamiento…', True, True),
        ('8', 0, 'Equipo del proyecto <projet@example.com>', 'Acta del comité', 'Aquí tienes el acta y los próximos pasos.', True, False),
        ('7', 1, 'Tomás Pérez <thomas@example.com>', 'Re: Presupuesto de la cocina', 'Gracias por el presupuesto, por nuestra parte está aprobado.', False, True),
        ('6', 2, 'Banco Ejemplo <info@example.com>', 'Tu extracto de noviembre', 'Tu extracto mensual ya está disponible.', False, False),
        ('5', 4, 'Sofía Lorenzo <sophie@example.com>', 'Fotos del fin de semana', '¡Las fotos van adjuntas!', False, True),
        ('4', 12, 'Asociación Los Amigos <contact@example.com>', 'Boletín informativo', 'El programa de salidas de diciembre.', False, False),
        ('3', 35, 'Marcos Díaz <marc@example.com>', 'Factura de octubre', 'Te adjunto la factura.', False, True),
    ]
if LANG == 'tr':
    MESSAGES = [
        ('9', 0, 'Elif Yılmaz <lea@example.com>', 'Perşembe günkü başlangıç toplantısı', 'Merhaba Ayşe, başlangıç toplantısı için perşembe saat 10’u öneriyorum…', True, True),
        ('8', 0, 'Proje Ekibi <projet@example.com>', 'Komite toplantı notları', 'Notlar ve sonraki adımlar aşağıda.', True, False),
        ('7', 1, 'Mehmet Demir <thomas@example.com>', 'Re: Mutfak teklifi', 'Teklif için teşekkürler, bizim tarafımızdan onaylandı.', False, True),
        ('6', 2, 'Örnek Bank <info@example.com>', 'Kasım ayı hesap özetiniz', 'Aylık hesap özetiniz hazır.', False, False),
        ('5', 4, 'Zeynep Kaya <sophie@example.com>', 'Hafta sonu fotoğrafları', 'Fotoğraflar ekte!', False, True),
        ('4', 12, 'Dostlar Derneği <contact@example.com>', 'Bülten', 'Aralık ayı gezi programı.', False, False),
        ('3', 35, 'Can Öztürk <marc@example.com>', 'Ekim faturası', 'Fatura ekte yer almaktadır.', False, True),
    ]
PERSONAL = dict(fr=('Projets', 'Famille'), en=('Projects', 'Family'), es=('Proyectos', 'Familia'), tr=('Projeler', 'Aile'))[LANG]


class Client:
    uidvalidity = '7'

    def folders(self):
        mine = [(name, name) for name in PERSONAL]
        return [('INBOX', 'Boîte de réception'), ('Drafts', 'Brouillons'), ('Sent', 'Envoyés'), ('Archive', 'Archives'),
                ('Junk', 'Spam'), ('Trash', 'Corbeille')] + mine  # Libellés internes : affichés traduits.

    def messages(self, folder, page, query=''):
        rows = [dict(uid=uid, subject=subject, sender=sender, folder='INBOX', uidvalidity='7',
                     date=format_datetime(NOW - timedelta(days=days, hours=2)), unread=unread, starred=uid == '7',
                     attachment=attachment, message_id=f'<{uid}@example.com>', references='', in_reply_to='', preview=preview)
                for uid, days, sender, subject, preview, unread, attachment in MESSAGES]
        return rows, len(rows)

    def action(self, *args):
        pass  # Marquer comme lu à l’ouverture : accepté par le serveur simulé.

    def message_raw(self, folder, uid):
        if LANG == 'es':
            return ('From: Lucía Fernández <lea@example.com>\r\nTo: camille@example.com\r\nSubject: Reunión de lanzamiento el jueves\r\n'
                    'Content-Type: text/plain; charset=utf-8\r\n\r\nHola, Camila:\r\n\r\nTe propongo el jueves a las 10 para '
                    'la reunión de lanzamiento del proyecto.\r\nEl orden del día va adjunto.\r\n\r\nUn saludo,\r\nLucía\r\n').encode()
        if LANG == 'tr':
            return ('From: Elif Yılmaz <lea@example.com>\r\nTo: camille@example.com\r\nSubject: Perşembe günkü başlangıç toplantısı\r\n'
                    'Content-Type: text/plain; charset=utf-8\r\n\r\nMerhaba Ayşe,\r\n\r\nProje başlangıç toplantısı için perşembe '
                    'saat 10’u öneriyorum.\r\nGündem ekte yer alıyor.\r\n\r\nİyi günler,\r\nElif\r\n').encode()
        if ENGLISH:
            return ('From: Leah Bennett <lea@example.com>\r\nTo: camille@example.com\r\nSubject: Kickoff meeting on Thursday\r\n'
                    'Content-Type: text/plain; charset=utf-8\r\n\r\nHi Camille,\r\n\r\nHow about Thursday at 10 a.m. for '
                    'the project kickoff meeting?\r\nThe agenda is attached.\r\n\r\nHave a nice day,\r\nLeah\r\n').encode()
        return ('From: Léa Bernard <lea@example.com>\r\nTo: camille@example.com\r\nSubject: Réunion de lancement jeudi\r\n'
                'Content-Type: text/plain; charset=utf-8\r\n\r\nBonjour Camille,\r\n\r\nJe te propose jeudi à 10 h pour '
                'la réunion de lancement du projet.\r\nL’ordre du jour est en pièce jointe.\r\n\r\nBonne journée,\r\nLéa\r\n').encode()


def main():
    out = ROOT / 'dist' / 'store' / ('' if LANG == 'fr' else LANG)
    out.mkdir(parents=True, exist_ok=True)
    MailService.client = lambda *args: Client()
    db = Database(Path(tempfile.mkdtemp()) / 'settings.db')
    db.save(ME)
    db.cache_put('unread', ME.id, {'INBOX': 2, PERSONAL[0]: 1}, ME.id)
    from mailclient.ui.main_window import MainWindow
    from mailclient.ui.compose_window import ComposeWindow
    from mailclient.ui.settings_dialog import SettingsDialog
    window = MainWindow(db, None, TLSPolicy(db), auto_load=False)
    window.resize(1920, 1080)
    window.show()
    window.reload_accounts()
    window.select_account(ME.id)
    process_until(lambda: not window.busy and window.table.count() == len(MESSAGES), 10)
    window.last_sync = datetime.now()
    window.update_connection()
    window.table.setCurrentRow(0)
    process_until(lambda: window.reader.mail is not None and not window.busy, 10)
    process_until(lambda: False, 1.5)
    window.grab().save(str(out / '1-boite-de-reception.png'))
    window.toggle_theme()
    process_until(lambda: False, 1.5)
    window.grab().save(str(out / '2-theme-sombre.png'))
    window.toggle_theme()
    replies = dict(
        es=dict(to='Lucía Fernández <lea@example.com>', subject='Re: Reunión de lanzamiento el jueves',
                body='Hola, Lucía:\n\nEl jueves a las 10 me viene perfecto. Prepararé la presentación.\n\nHasta el jueves,\nCamila'),
        tr=dict(to='Elif Yılmaz <lea@example.com>', subject='Re: Perşembe günkü başlangıç toplantısı',
                body='Merhaba Elif,\n\nPerşembe saat 10 benim için çok uygun. Sunumu hazırlayacağım.\n\nPerşembe görüşmek üzere,\nAyşe'))
    reply = replies.get(LANG) or (dict(to='Leah Bennett <lea@example.com>', subject='Re: Kickoff meeting on Thursday',
                  body='Hi Leah,\n\nThursday at 10 works perfectly for me. I’ll prepare the presentaton.\n\nSee you Thursday,\nCamille')
             if ENGLISH else
             dict(to='Léa Bernard <lea@example.com>', subject='Re: Réunion de lancement jeudi',
                  body='Bonjour Léa,\n\nJeudi 10 h me convient parfaitement. Je préparre la présentation.\n\nÀ jeudi,\nCamille'))
    composer = ComposeWindow(window.service, [ME], ME, reply,
                             parent=window)
    composer.resize(1366, 900)
    composer.show()
    process_until(lambda: False, 1.5)
    composer.grab().save(str(out / '3-redaction.png'))
    composer.saved_revision = composer.revision
    composer.close()
    dialog = SettingsDialog(db, window, 'Général')
    dialog.resize(1366, 860)
    dialog.show()
    process_until(lambda: False, 1)
    dialog.grab().save(str(out / '4-preferences.png'))
    dialog.reject()
    window.reader.shutdown()
    print('Captures :', out)


if __name__ == '__main__':
    main()
