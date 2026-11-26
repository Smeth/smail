"""Audit visuel d’une langue : ouvre chaque fenêtre de Sirro Mail, en fait une capture et signale les textes coupés.

  python tools/ui_audit.py --lang es               -> dist/ui-audit/es-100/*.png + rapport
  python tools/ui_audit.py --lang tr --scale 1.5   -> dist/ui-audit/tr-150/*.png + rapport

Signale aussi une barre de défilement horizontale (contenu plus large que sa zone). Un texte est « coupé » quand la place donnée par la mise en page est plus petite que celle qu’il demande :
libellé sur une ligne plus large que son widget, bouton ou case à cocher plus étroit que sa taille idéale,
libellé à plusieurs lignes plus haut que la place reçue, élément de liste plus large que la liste.
Données d’exemple uniquement (serveur simulé de store_screenshots), aucun réseau.
"""
import os
import sys
from pathlib import Path

ARGS = sys.argv[1:]
LANG = ARGS[ARGS.index('--lang') + 1] if '--lang' in ARGS else 'fr'
SCALE = ARGS[ARGS.index('--scale') + 1] if '--scale' in ARGS else '1'
os.environ['QT_SCALE_FACTOR'] = SCALE  # Avant la création de QApplication.
os.environ.setdefault('QT_QPA_PLATFORM', 'windows')  # Vraies polices : en « offscreen », les mesures sont fausses.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
sys.argv = [sys.argv[0], '--lang', LANG]
import store_screenshots as sample  # noqa: E402  (langue choisie, données d’exemple, QApplication)

from PySide6.QtCore import Qt  # noqa: E402
from mailclient.ui.view_models import MessageList  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QComboBox, QLabel, QListWidget, QPushButton,  # noqa: E402
                               QRadioButton, QScrollArea, QWidget)

OUT = ROOT / 'dist' / 'ui-audit' / f'{LANG}-{round(float(SCALE) * 100)}'
problems = []


def visible_text(widget):
    if isinstance(widget, QLabel):
        return '' if widget.textFormat() == Qt.RichText or widget.pixmap() is not None and not widget.pixmap().isNull() else widget.text()
    return widget.text() if isinstance(widget, QAbstractButton) else ''


def inspect(name, root):
    """Textes qui ne tiennent pas dans la place reçue (widgets visibles seulement)."""
    for widget in [root, *root.findChildren(QWidget)]:
        if not widget.isVisibleTo(root) or widget.width() <= 1:
            continue
        text = visible_text(widget).replace('&&', '&')
        if isinstance(widget, QLabel) and text.strip() and not text.lstrip().startswith('<'):
            metrics = widget.fontMetrics()
            room = widget.contentsRect().width() - 2 * widget.margin() - 2 * widget.indent() if widget.indent() > 0 else \
                widget.contentsRect().width() - 2 * widget.margin()
            if not widget.wordWrap():
                needed = max(metrics.horizontalAdvance(line) for line in text.split('\n'))
                if needed > room + 1:
                    problems.append((name, 'libellé coupé', text, needed, room))
            elif widget.heightForWidth(widget.width()) > widget.height() + 2:
                problems.append((name, 'libellé tronqué en hauteur', text, widget.heightForWidth(widget.width()), widget.height()))
        elif isinstance(widget, (QPushButton, QCheckBox, QRadioButton)) and text.strip():
            if widget.sizeHint().width() > widget.width() + 1:
                problems.append((name, 'bouton coupé' if isinstance(widget, QPushButton) else 'case coupée', text,
                                 widget.sizeHint().width(), widget.width()))
        elif isinstance(widget, QComboBox) and widget.currentText():
            if widget.minimumSizeHint().width() > widget.width() + 1 or \
                    widget.fontMetrics().horizontalAdvance(widget.currentText()) + 40 > widget.width():
                problems.append((name, 'liste déroulante étroite', widget.currentText(),
                                 widget.fontMetrics().horizontalAdvance(widget.currentText()) + 40, widget.width()))
        elif isinstance(widget, QScrollArea) and widget.horizontalScrollBar().isVisible() and widget.widget() is not None:
            problems.append((name, 'défilement horizontal', type(widget.widget()).__name__,
                             widget.widget().minimumSizeHint().width(), widget.viewport().width()))
        elif isinstance(widget, QListWidget) and not isinstance(widget, MessageList):  # Lignes dessinées sur mesure.
            room = widget.viewport().width()
            for row in range(widget.count()):
                item = widget.item(row)
                if item.isHidden() or widget.itemWidget(item) is not None:
                    continue
                needed = widget.fontMetrics().horizontalAdvance(item.text().split('\n')[0]) + 40
                if needed > room + 1 and widget.wordWrap() is False and widget.objectName() in ('Nav', 'SettingsNav', ''):
                    problems.append((name, 'élément de liste coupé', item.text(), needed, room))


def shot(name, widget, settle=0.6):
    widget.show()
    widget.raise_()
    sample.process_until(lambda: False, settle)
    widget.grab().save(str(OUT / f'{name}.png'))
    inspect(name, widget)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('*.png'):
        old.unlink()
    import tempfile
    from mailclient.core.service import MailService
    from mailclient.core.tls_policy import CertificateAlert, TLSPolicy
    from mailclient.core.parser import Attachment
    from mailclient.storage.database import Database
    from mailclient.ui.main_window import MainWindow
    from mailclient.ui.compose_window import ComposeWindow
    from mailclient.ui.settings_dialog import SettingsDialog
    from mailclient.ui.account_dialog import AccountDialog
    from mailclient.ui.rules_dialog import RuleDialog
    from mailclient.ui.search_dialog import SearchDialog
    from mailclient.ui.outbox_dialog import OutboxDialog
    from mailclient.ui.original_dialog import OriginalDialog
    from mailclient.ui.schedule_dialog import ScheduleDialog
    from mailclient.ui.cert_dialog import CertificateDialog
    from mailclient.ui.attachment_preview import AttachmentPreview
    from mailclient.ui.message_window import MessageWindow
    from mailclient.i18n import tr
    MailService.client = lambda *args: sample.Client()
    db = Database(Path(tempfile.mkdtemp()) / 'settings.db')
    db.save(sample.ME)
    window = MainWindow(db, None, TLSPolicy(db), auto_load=False)
    window.resize(1366, 800)
    window.show()
    window.reload_accounts()
    window.select_account(sample.ME.id)
    sample.process_until(lambda: not window.busy and window.table.count() == len(sample.MESSAGES), 10)
    window.table.setCurrentRow(0)
    sample.process_until(lambda: window.reader.mail is not None and not window.busy, 10)
    shot('01-principale', window)
    opened = window.reader.mail
    window.resize(1024, 700)  # Fenêtre plus étroite : là où les libellés longs souffrent d’abord.
    shot('02-principale-etroite', window)
    window.resize(1366, 800)
    for row in (1, 2):
        window.table.item(row).setSelected(True)
    shot('03-selection-multiple', window)
    window.table.clearSelection()
    window.table.setCurrentRow(0)
    window.notify(tr('{count} message{valeur} déplacé{valeur} {where}.').format(count=3, valeur='s', where=tr('dans « {label} »').format(label=tr('Archives'))),
                  tr('Annuler'), lambda: None)
    shot('04-notification', window)
    window.filter_buttons['Non lus'].click() if 'Non lus' in getattr(window, 'filter_buttons', {}) else None
    shot('05-filtre-non-lus', window)
    if 'Tous' in getattr(window, 'filter_buttons', {}):
        window.filter_buttons['Tous'].click()

    window.table.setCurrentRow(0)
    sample.process_until(lambda: window.reader.mail is not None and not window.busy, 10)
    window.database.set_setting('reply_location', 'inline')
    window.compose('reply')
    window.reader.inline_compose.quote_toggle.setChecked(True)
    shot('06-reponse-integree', window)
    window.reader.inline_compose.saved_revision = window.reader.inline_compose.revision
    window.reader.inline_compose.close()
    dialogs = []
    composer = ComposeWindow(window.service, [sample.ME], sample.ME, parent=window)
    composer.resize(1100, 760)
    shot('10-redaction', composer)
    dialogs.append(composer)
    settings = SettingsDialog(db, window)
    settings.resize(1000, 800)
    for index in range(settings.nav.count()):
        settings.nav.setCurrentRow(index)
        shot(f'20-preferences-{index + 1}', settings, 0.3)
    dialogs.append(settings)
    for name, dialog in (('30-nouveau-compte', AccountDialog(db, None, TLSPolicy(db), window)),
                         ('31-parametres-compte', AccountDialog(db, None, TLSPolicy(db), window, sample.ME)),
                         ('32-regle', RuleDialog(db, [sample.ME], parent=window)),
                         ('33-recherche', SearchDialog('', window)),
                         ('34-boite-envoi', OutboxDialog(db, [sample.ME], window)),
                         ('35-original', OriginalDialog(sample.Client().message_raw('INBOX', '9'), 'Sujet', window)),
                         ('36-reporter', ScheduleDialog(tr('Reporter'), tr('Le message quitte la réception et y revient, non lu, à l’heure choisie '
                                                        '(dossier « Reportés » sur le serveur ; Sirro Mail doit être ouvert à ce moment-là).'), 'snooze', window)),
                         ('37-programmer', ScheduleDialog(tr('Programmer l’envoi'), tr('Programmer l’envoi'), 'send', window)),
                         ('38-certificat', CertificateDialog(CertificateAlert(sample.ME.id, 'imap:mail.example.com:993', 'ab' * 32,
                                                             'CN=Example CA', '2026-01-01 → 2027-01-01', tr('Certificat auto-signé')), window)),
                         ('39-apercu-piece-jointe', AttachmentPreview(Attachment('notes.txt', 'text/plain', 'Bonjour\nLigne 2'.encode()), parent=window)),
                         ('40-message-fenetre', MessageWindow(opened, sample.ME))):
        shot(name, dialog)
        dialogs.append(dialog)
    window.open_palette()
    shot('41-palette', window.palette_dialog)
    for dialog in dialogs + [window.palette_dialog]:
        dialog.hide()
    window.reader.shutdown()
    report = OUT / 'rapport.txt'
    lines = [f'{name} · {kind} · « {text[:90]} » · demande {needed} px, reçoit {room} px'
             for name, kind, text, needed, room in problems]
    report.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'{len(problems)} problème(s) — {OUT}')
    for line in lines:
        print(line)


if __name__ == '__main__':
    main()
