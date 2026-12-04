"""Visionneuse isolée ; aucun lien ni téléchargement WebEngine autorisé."""
from mailclient.ui.view_models import human_size
from mailclient.i18n import tr, N_, subject_text
from mailclient.ui.components import safe_rich
from pathlib import Path
from html.parser import HTMLParser
from email.utils import parseaddr, parsedate_to_datetime
from PySide6.QtCore import Qt, QTimer, QUrl, QSaveFile, QIODevice, QBuffer, Signal
import re
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTabWidget, QPlainTextEdit, QListWidget, QListWidgetItem, QFileDialog, QMessageBox, QScrollArea, QSizePolicy, QMenu)
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings,
                                    QWebEngineUrlRequestInterceptor, QWebEngineUrlRequestInfo,
                                    QWebEngineUrlScheme, QWebEngineUrlSchemeHandler, QWebEngineUrlRequestJob)
from PySide6.QtWebEngineWidgets import QWebEngineView
from mailclient.core.parser import Mail
from mailclient.core.html_security import safe_document, dangerous_filename, mark_from_internet
from mailclient.core.unsubscribe import options as unsubscribe_options
from mailclient.ui.components import label, Button, Banner, Card, IconLabel
from mailclient.ui.dialog_shell import appearance
from mailclient.ui.attachment_widgets import AttachmentGrid, thumbnail
from mailclient.core.sync import Runner
from mailclient.ui.icons import icon
from PySide6.QtGui import QIcon, QPixmap
from shiboken6 import isValid


class RemoteImages(HTMLParser):
    """Détecte uniquement les images autorisables dans le HTML déjà assaini."""
    def __init__(self, document):
        super().__init__()
        self.found = False
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        if tag == 'img':
            source = dict(attrs).get('src','').lower()
            self.found |= source.startswith(('https://','http://'))

SCHEME = QWebEngineUrlScheme(b'smail')
SCHEME.setSyntax(QWebEngineUrlScheme.Syntax.Host)
SCHEME.setFlags(QWebEngineUrlScheme.LocalScheme)
QWebEngineUrlScheme.registerScheme(SCHEME)

class DocumentHandler(QWebEngineUrlSchemeHandler):
    """Document servi uniquement en mémoire, sans limite d’URL data de 2 Mio."""
    def __init__(self, parent):
        super().__init__(parent)
        self.content = b''
        self.buffers = {}

    def requestStarted(self, job):
        if job.requestUrl().host() != 'message' or job.requestUrl().path() != '/current':
            job.fail(QWebEngineUrlRequestJob.UrlNotFound)
            return
        buffer = QBuffer(job)
        buffer.setData(self.content)
        buffer.open(QIODevice.ReadOnly)
        self.buffers[id(job)] = buffer
        job.destroyed.connect(lambda obj=None, key=id(job): self.buffers.pop(key, None))
        job.reply(b'text/html', buffer)

class ImageInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.remote = False

    def interceptRequest(self, info):
        scheme = info.requestUrl().scheme().lower()
        kind = info.resourceType()
        allowed = scheme in {'data', 'about'}
        if scheme == 'smail':
            allowed = kind == QWebEngineUrlRequestInfo.ResourceTypeMainFrame
        if scheme in {'https', 'http'}:
            allowed = self.remote and kind == QWebEngineUrlRequestInfo.ResourceTypeImage
        info.block(not allowed)
        if allowed and scheme in {'http', 'https'}:
            info.setHttpHeader(b'Referer', b'')

class MailPage(QWebEnginePage):
    link_clicked = None  # Fonction appelée avec l’adresse d’un lien cliqué (voir MailView.open_link).

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        if navigation_type == QWebEnginePage.NavigationTypeLinkClicked:
            if url.scheme().lower() in {'http', 'https', 'mailto'} and self.link_clicked is not None:
                QTimer.singleShot(0, lambda: self.link_clicked(url))  # Après le retour de WebEngine.
            return False  # Jamais de navigation dans le lecteur.
        return is_main_frame and url.scheme() in {'data', 'about', 'smail'}


class LinkTexts(HTMLParser):
    """Texte visible de chaque lien d’un document : un lien qui affiche une autre adresse que sa destination
    (« www.banque.fr » vers un autre site) demande confirmation avant de s’ouvrir."""
    def __init__(self, document):
        super().__init__()
        self.texts, self.href = {}, None
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href')
            if self.href:
                self.texts.setdefault(self.href, [])
                self.texts[self.href].append('')

    def handle_endtag(self, tag):
        if tag == 'a':
            self.href = None

    def handle_data(self, data):
        if self.href:
            self.texts[self.href][-1] += data


def host_of(text: str) -> str:
    """Domaine annoncé par un texte (« https://www.banque.fr/x », « banque.fr ») ou chaîne vide."""
    match = re.match(r'^\s*(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?:[/:?#]\S*)?\s*$', text, re.I)
    return match[1].lower() if match and re.search(r'\.[a-z]{2,}$', match[1], re.I) else ''


def misleading(href: str, texts) -> str:
    """Domaine affiché qui ne correspond pas à la vraie destination du lien, sinon chaîne vide."""
    target = (QUrl(href).host() or '').lower().removeprefix('www.')
    for text in texts:
        shown = host_of(text)
        if shown and target and not (target == shown or target.endswith('.' + shown) or shown.endswith('.' + target)):
            return shown
    return ''

def print_document(mail):
    """Document imprimable : en-tête du message puis corps nettoyé (aucune image distante)."""
    import html as html_module
    from PySide6.QtGui import QTextDocument
    safe = safe_document(mail, remote_images=False, dark=False)
    body = safe.split('<body>', 1)[-1].rsplit('</body>', 1)[0]
    rows = [(tr('De'), mail.sender), (tr('À'), mail.recipients), (tr('Cc'), mail.cc), (tr('Date'), mail.date)]
    header = ''.join(f'<tr><td style="color:#56657a;padding-right:12px">{name}</td><td>{html_module.escape(value)}</td></tr>'
                     for name, value in rows if value)
    class SafeDocument(QTextDocument):  # Impression : aucune ressource externe (fichier, partage réseau).
        def loadResource(self, kind, url):
            from mailclient.ui.components import safe_resource
            return safe_resource(kind, url)
    document = SafeDocument()
    document.setDefaultStyleSheet('body{font-family:"Segoe UI",Arial,sans-serif;font-size:11pt}')
    document.setHtml(f'<h2>{html_module.escape(subject_text(mail.subject))}</h2><table>{header}</table><hr>{body}'
                     + (f'<p style="color:#56657a">{tr("Pièces jointes :")} {html_module.escape(", ".join(a.name for a in mail.attachments))}</p>'
                        if mail.attachments else ''))
    return document

class MailView(QWidget):
    mailtoRequested = Signal(str)  # Lien mailto: cliqué dans un message : nouveau message prérempli.
    replyRequested = Signal()
    replyAllRequested = Signal()
    forwardRequested = Signal()
    archiveRequested = Signal()
    deleteRequested = Signal()
    starRequested = Signal()
    readRequested = Signal()
    threadMessageRequested = Signal(int)
    unsubscribeRequested = Signal()
    inviteAnswered = Signal(str)
    inviteImportRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mail: Mail | None = None
        self.disposed = False
        self.dark = False
        self.theme = appearance()
        self.preview_runner = Runner(self,None)
        self.preview_revision = 0
        self.setObjectName('ReaderWorkspace')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(10)
        self.action_buttons = []
        self.more_menu = QMenu(self)
        for name,title,signal in [('archive',N_('Archiver'),self.archiveRequested),('trash-2',N_('Supprimer'),self.deleteRequested),
                                  ('star',N_('Suivre / ne plus suivre'),self.starRequested),('mail',N_('Marquer comme lu / non lu'),self.readRequested)]:
            title = tr(title)
            button = Button('',self.theme,name,tooltip=title,parent=self)
            button.hide()
            button.clicked.connect(lambda checked=False,s=signal:s.emit())
            self.action_buttons.append(button)
            action = self.more_menu.addAction(title,button.click)
            action.setIcon(icon(name,self.theme.colors['text']))
        self.more_menu.aboutToShow.connect(self.update_more_menu)
        self.subject_card = Card('ReaderSubject',12)
        layout.addWidget(self.subject_card)
        self.metadata = QScrollArea()
        self.metadata.setWidgetResizable(True)
        self.metadata.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.metadata.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.metadata.setMinimumHeight(0)
        self.metadata.setMaximumHeight(80)
        self.subject = label('','ReaderSubjectText',True)
        self.subject.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.subject.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.metadata.setWidget(self.subject)
        self.subject_card.box.addWidget(self.metadata)
        # Lecture empilée : messages antérieurs repliés au-dessus du message ouvert, suivants en dessous.
        self.thread_current = -1
        self.thread_card = Card('ReaderThread',8)
        self.thread_title = label('','Eyebrow')
        self.thread_card.box.addWidget(self.thread_title)
        self.thread_list = self.thread_list_widget(tr('Messages précédents de la conversation, Entrée pour lire'), 0)
        self.thread_card.box.addWidget(self.thread_list)
        self.thread_card.hide()
        layout.addWidget(self.thread_card)
        self.thread_after_card = Card('ReaderThread',8)
        self.thread_after = self.thread_list_widget(tr('Messages suivants de la conversation, Entrée pour lire'), 1)
        self.thread_after_card.box.addWidget(self.thread_after)
        self.thread_after_card.hide()
        self.message_card = Card('ReaderMessage',16)
        self.message_card.box.setSpacing(8)
        layout.addWidget(self.message_card,1)
        layout.addWidget(self.thread_after_card)
        message_layout = self.message_card.box
        sender_row = QHBoxLayout()
        sender_row.setSpacing(10)
        self.avatar = label('','ReaderAvatar')
        self.avatar.setFixedSize(42,42)
        self.avatar.setAlignment(Qt.AlignCenter)
        sender_row.addWidget(self.avatar,0,Qt.AlignTop)
        sender_info = QVBoxLayout()
        sender_info.setSpacing(3)
        self.sender_name = label('','ReaderSender')
        self.sender_name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.sender_name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.sender_address = label('','Small')
        self.sender_address.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.recipient_summary = label('','Small')
        self.recipient_summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        sender_info.addWidget(self.sender_name)
        sender_info.addWidget(self.sender_address)
        sender_info.addWidget(self.recipient_summary)
        sender_row.addLayout(sender_info,1)
        header_actions = QVBoxLayout()
        header_actions.setSpacing(2)
        response = QHBoxLayout()
        response.setSpacing(2)
        for title,name,signal in [('Répondre','reply',self.replyRequested),('Répondre à tous','reply-all',self.replyAllRequested),('Transférer','forward',self.forwardRequested)]:
            button = Button('',self.theme,name,tooltip=tr(title))
            button.setFixedSize(32,32)
            button.setMinimumHeight(32)
            button.clicked.connect(lambda checked=False,s=signal:s.emit())
            self.action_buttons.append(button)
            response.addWidget(button)
        self.paper_button = Button('',self.theme,'sun',tooltip=tr('Afficher le message sur fond sombre'))
        self.paper_button.setFixedSize(32,32)
        self.paper_button.setMinimumHeight(32)
        self.paper_button.clicked.connect(self.toggle_paper)
        self.paper_button.hide()
        response.addWidget(self.paper_button)
        self.more_button = Button('…',self.theme,tooltip=tr('Autres actions et mode de lecture'))
        self.more_button.setObjectName('ReaderMore')
        self.more_button.setMinimumSize(36,32)  # Pas de taille fixe : « … » et la flèche du menu restent entiers à 150 %.
        self.more_button.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.more_button.setMenu(self.more_menu)
        response.addWidget(self.more_button)
        header_actions.addLayout(response)
        self.date_label = label('','Small')
        self.date_label.setAlignment(Qt.AlignRight)
        header_actions.addWidget(self.date_label)
        sender_row.addLayout(header_actions)
        message_layout.addLayout(sender_row)
        self.headers = QLabel()
        self.headers.setObjectName('Small')
        self.headers.setTextFormat(Qt.PlainText)
        self.headers.setWordWrap(True)
        self.headers.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.headers.setMaximumHeight(80)
        message_layout.addWidget(self.headers)
        self.more_menu.addSeparator()
        self.details_action = self.more_menu.addAction(tr('Afficher les détails du message'))
        self.details_action.setCheckable(True)
        self.details_action.toggled.connect(self.headers.setVisible)
        self.remote_banner = Banner(tr('Images distantes bloquées'),tr('Les images peuvent signaler votre lecture à l’expéditeur.'),self.theme,'Info','image-off',tr('Afficher les images'))
        self.images = self.remote_banner.action
        self.images.setToolTip(tr('Les images distantes peuvent signaler votre lecture à l’expéditeur.'))
        self.images.clicked.connect(self.show_images)
        message_layout.addWidget(self.remote_banner)
        self.danger_banner = Banner(tr('Pièce jointe potentiellement dangereuse'),tr('Ce fichier peut exécuter du code. Il ne sera jamais ouvert automatiquement.'),self.theme,'Danger','shield-alert')
        message_layout.addWidget(self.danger_banner)
        self.unsubscribe_banner = Banner(tr('Liste de diffusion'),tr('Vous pouvez vous désabonner sans ouvrir de lien dans le message.'),
                                         self.theme,'Info','mail-minus',tr('Se désabonner'))
        self.unsubscribe_banner.action.clicked.connect(self.unsubscribeRequested.emit)
        message_layout.addWidget(self.unsubscribe_banner)
        # Invitation de calendrier : résumé et réponse à l’organisateur.
        self.invite = None
        self.invite_card = Card('Info',12)
        invite_row = QHBoxLayout()
        invite_row.addWidget(IconLabel('clock',self.theme,'accent'),0,Qt.AlignTop)
        invite_text = QVBoxLayout()
        self.invite_title = label('','Bold',True)
        self.invite_details = label('','Small',True)
        invite_text.addWidget(self.invite_title)
        invite_text.addWidget(self.invite_details)
        invite_row.addLayout(invite_text,1)
        self.invite_card.box.addLayout(invite_row)
        invite_buttons = QHBoxLayout()
        self.invite_buttons = {}
        for partstat,text,role in (('ACCEPTED',N_('Accepter'),'Primary'),('TENTATIVE',N_('Provisoire'),'Secondary'),('DECLINED',N_('Refuser'),'Secondary')):
            button = Button(tr(text),self.theme,role=role,tooltip=tr('Envoie votre réponse à l’organisateur'))
            button.clicked.connect(lambda checked=False,value=partstat:self.inviteAnswered.emit(value))
            invite_buttons.addWidget(button)
            self.invite_buttons[partstat] = button
        self.invite_import = Button(tr('Ajouter au calendrier'),self.theme,'download','Secondary',
                                    tr('Ouvre l’invitation dans l’application de calendrier de Windows'))
        self.invite_import.clicked.connect(self.inviteImportRequested.emit)
        invite_buttons.addStretch()
        invite_buttons.addWidget(self.invite_import)
        self.invite_card.box.addLayout(invite_buttons)
        message_layout.addWidget(self.invite_card)
        self.empty_message = label(tr('Sélectionnez un message pour le lire.'),'Subtitle',True)
        self.empty_message.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.empty_message,1)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.setMinimumHeight(180)
        self.tabs.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setTabChangesFocus(True)
        self.web = QWebEngineView()
        self.web.setContextMenuPolicy(Qt.NoContextMenu)
        self.profile = QWebEngineProfile(self.web)  # Sans nom : profil privé en mémoire.
        self.profile.setHttpCacheType(QWebEngineProfile.MemoryHttpCache)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.NoPersistentCookies)
        self.profile.downloadRequested.connect(lambda download: download.cancel())
        self.interceptor = ImageInterceptor(self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.document = DocumentHandler(self.profile)
        self.profile.installUrlSchemeHandler(b'smail', self.document)
        self.generation = 0
        self.web.setPage(MailPage(self.profile, self.web))
        settings = self.web.settings()
        for option in (QWebEngineSettings.JavascriptEnabled, QWebEngineSettings.JavascriptCanOpenWindows,
                       QWebEngineSettings.LocalContentCanAccessFileUrls, QWebEngineSettings.LocalContentCanAccessRemoteUrls,
                       QWebEngineSettings.PluginsEnabled, QWebEngineSettings.PdfViewerEnabled,
                       QWebEngineSettings.HyperlinkAuditingEnabled, QWebEngineSettings.DnsPrefetchEnabled):
            settings.setAttribute(option, False)
        self.tabs.addTab(self.web, tr('HTML sécurisé'))
        self.tabs.addTab(self.text, tr('Texte brut'))
        self.print_action = self.more_menu.addAction(tr('Imprimer…'), self.print_message)
        self.plain_action = self.more_menu.addAction(tr('Lire en texte brut'))
        self.plain_action.setCheckable(True)
        self.plain_action.toggled.connect(lambda checked:self.tabs.setCurrentIndex(1 if checked else 0))
        self.tabs.currentChanged.connect(lambda index:self.plain_action.setChecked(index == 1))
        self.attachment_section = QWidget()
        attachment_layout = QVBoxLayout(self.attachment_section)
        attachment_layout.setContentsMargins(0,0,0,0)
        attachment_layout.setSpacing(2)
        attachment_header = QHBoxLayout()
        self.attachment_title = Button(tr('Pièces jointes'),self.theme,'paperclip',tooltip=tr('Afficher ou masquer les pièces jointes'))
        self.attachment_title.setCheckable(True)
        self.attachment_title.setChecked(False)
        attachment_header.addWidget(self.attachment_title)
        attachment_header.addStretch()
        self.save_button = Button(tr('Enregistrer…'),self.theme,'download','Secondary',tooltip=tr('Enregistrer la pièce jointe sélectionnée'))
        self.save_button.clicked.connect(self.save_attachment)
        self.preview_button = Button(tr('Aperçu'),self.theme,'file-text','Secondary',tooltip=tr('Aperçu de la pièce jointe sélectionnée (double-clic)'))
        self.preview_button.clicked.connect(self.preview_attachment)
        self.save_all_button = Button(tr('Tout enregistrer…'),self.theme,'download','Secondary',
                                      tooltip=tr('Enregistrer toutes les pièces jointes dans un dossier'))
        self.save_all_button.clicked.connect(self.save_all_attachments)
        attachment_header.addWidget(self.preview_button)
        attachment_header.addWidget(self.save_button)
        attachment_header.addWidget(self.save_all_button)
        attachment_layout.addLayout(attachment_header)
        self.attachments = AttachmentGrid(removable=False)
        self.attachments.setAcceptDrops(False)
        self.attachments.viewport().setAcceptDrops(False)
        self.attachment_title.toggled.connect(self.attachments.setVisible)
        self.attachments.currentRowChanged.connect(lambda row: self.save_button.setEnabled(row >= 0))
        self.attachments.currentRowChanged.connect(self.update_preview_button)
        self.attachments.itemDoubleClicked.connect(lambda item: self.preview_attachment())
        attachment_layout.addWidget(self.attachments)
        message_layout.addWidget(self.attachment_section)
        message_layout.addWidget(self.tabs,1)
        self.reply_bar = QWidget()
        reply_row = QHBoxLayout(self.reply_bar)
        reply_row.setContentsMargins(0,4,0,0)
        reply_row.setSpacing(8)
        self.bottom_buttons = {}
        for key,title,name,signal in [('reply',N_('Répondre'),'reply',self.replyRequested),
                                      ('reply_all',N_('Répondre à tous'),'reply-all',self.replyAllRequested),
                                      ('forward',N_('Transférer'),'forward',self.forwardRequested)]:
            button = Button(tr(title),self.theme,name,'Secondary')
            button.clicked.connect(lambda checked=False,s=signal:s.emit())
            reply_row.addWidget(button)
            self.action_buttons.append(button)
            self.bottom_buttons[key] = button
        reply_row.addStretch()
        message_layout.addWidget(self.reply_bar)
        self.dark_messages = False  # Messages mis en forme assombris (bouton lune) ; mémorisé par store.
        self.store = None  # Base des réglages (fenêtre principale) : le choix fond clair / sombre est retenu.
        self.web.page().link_clicked = self.open_link
        self.inline_compose = None  # Réponse ouverte sous le message (réglage « dans le volet de lecture »).
        self.compose_scroll = None  # Message puis réponse, un seul défilement, pendant une réponse intégrée.
        self.reveal_timer = QTimer(self)
        self.reveal_timer.setSingleShot(True)
        self.reveal_timer.setInterval(300)
        self.reveal_timer.timeout.connect(self.reveal_reply)
        self.web.page().contentsSizeChanged.connect(self.fit_message)
        self.tabs.currentChanged.connect(self.fit_message)
        self.web.page().linkHovered.connect(self.link_hovered)
        self.link_texts = {}
        self.clear()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_subject()

    def fit_subject(self):
        # Un sujet court ne réserve qu'une ligne ; les sujets longs restent défilables.
        height = self.subject.heightForWidth(max(100,self.width()-28))
        self.metadata.setFixedHeight(max(28,min(80,height)))

    def update_more_menu(self):
        for action,button in zip(self.more_menu.actions()[:4],self.action_buttons[:4]):
            action.setEnabled(button.isEnabled())
            action.setIcon(button.icon())

    def set_actions_enabled(self, enabled):
        for button in self.action_buttons:
            button.setEnabled(enabled)

    def shutdown(self):
        """Détruit la page avant son profil, comme requis par WebEngine."""
        if self.disposed:
            return
        self.follow_wheel(False)
        self.disposed = True
        from shiboken6 import delete
        self.web.stop()
        delete(self.web.page())
        delete(self.profile)

    def closeEvent(self, event):
        self.shutdown()
        super().closeEvent(event)

    def thread_list_widget(self, name, side):
        widget = QListWidget()
        widget.setObjectName('ThreadList')
        widget.setAccessibleName(name)
        widget.setWordWrap(False)
        widget.setTextElideMode(Qt.ElideRight)
        widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        def emit(item, side=side, widget=widget):
            offset = 0 if side == 0 else self.thread_current + 1
            self.threadMessageRequested.emit(offset + widget.row(item))
        widget.itemActivated.connect(emit)
        widget.itemClicked.connect(emit)
        return widget

    @staticmethod
    def fill_thread_list(widget, entries, above=False):
        widget.clear()
        for title,extract,unread,tooltip in entries:
            item = QListWidgetItem(('● ' if unread else '') + title + ('\n' + extract if extract else ''))
            item.setToolTip(safe_rich(tooltip))
            font = item.font()
            font.setBold(unread)
            item.setFont(font)
            widget.addItem(item)
        rows = min(len(entries), 4)  # Au-delà, la liste défile : le message ouvert garde la place.
        widget.setFixedHeight(sum(widget.sizeHintForRow(i) for i in range(rows)) + 8 if entries else 0)
        widget.setVisible(bool(entries))
        if entries:  # Au-dessus, le message juste avant celui ouvert reste visible.
            widget.scrollToBottom() if above else widget.scrollToTop()

    def set_thread(self, entries, current=-1, elsewhere=0):
        """entries : [(qui · quand, extrait, non lu, info-bulle)] du plus ancien au plus récent ; current : message ouvert.
        Moins de deux messages : lecture simple, sans bandeau."""
        visible = len(entries) > 1 and 0 <= current < len(entries)
        self.thread_current = current if visible else -1
        self.fill_thread_list(self.thread_list, entries[:current] if visible else [], above=True)
        self.fill_thread_list(self.thread_after, entries[current+1:] if visible else [])
        self.thread_title.setText(tr('CONVERSATION · {valeur} MESSAGES · MESSAGE {valeur2} SUR {valeur}').format(valeur=len(entries), valeur2=current+1)
                                  + (tr(' · DONT {elsewhere} DANS D’AUTRES DOSSIERS').format(elsewhere=elsewhere) if elsewhere else ''))
        self.thread_card.setVisible(visible)
        self.thread_after_card.setVisible(visible and current < len(entries) - 1)

    def show_compose(self, window):
        """Rédaction intégrée, comme Outlook : le message en entier, puis la réponse, dans un seul défilement."""
        from PySide6.QtWidgets import QFrame, QScrollArea
        self.close_compose()
        self.inline_compose = window
        window.set_inline(True)
        layout = self.layout()
        self.compose_scroll = QScrollArea()
        self.compose_scroll.setObjectName('ReaderComposeScroll')
        self.compose_scroll.setFrameShape(QFrame.NoFrame)
        self.compose_scroll.setWidgetResizable(True)
        self.compose_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column = QWidget()
        column.setObjectName('ReaderComposeColumn')
        column_layout = QVBoxLayout(column)
        column_layout.setContentsMargins(0, 0, 0, 0)
        column_layout.setSpacing(10)
        layout.insertWidget(layout.indexOf(self.message_card), self.compose_scroll, 1)
        column_layout.addWidget(self.message_card)
        column_layout.addWidget(window)
        self.compose_scroll.setWidget(column)
        self.message_card.show()
        for widget in (self.thread_card, self.thread_after_card):
            widget.hide()
        self.reply_bar.hide()  # Déjà en train de répondre.
        # La réponse garde une vraie zone de saisie ; le message prend la hauteur de son contenu (fit_message).
        window.setMinimumHeight(max(window.minimumSizeHint().height(), 440))
        self.tabs.setMinimumHeight(80)  # Petite d’abord : la page mesurée est alors celle du contenu.
        self.tabs.setMaximumHeight(80)
        QTimer.singleShot(0, self, self.fit_message)
        window.closed.connect(lambda: self.release_compose(window))
        window.show()
        self.follow_wheel(True)
        self.reveal_compose = True  # Hauteur du message stabilisée : la réponse entière à l’écran.
        self.reveal_timer.start()

    def reveal_reply(self):
        if getattr(self, 'reveal_compose', False) and self.inline_compose is not None and self.compose_scroll is not None:
            self.reveal_compose = False
            self.compose_scroll.ensureWidgetVisible(self.inline_compose, 0, 0)

    def fit_message(self, *_):
        """Pendant une réponse intégrée : le message s’affiche en entier (pas de défilement interne), c’est tout le
        volet qui défile."""
        if getattr(self, 'compose_scroll', None) is None:
            return
        if self.tabs.currentIndex() == 0:
            # Hauteur de la page + cadre des onglets : point fixe (la page mesure au moins la hauteur de la vue, une
            # marge ajoutée à chaque mesure la ferait grandir sans fin).
            frame = max(0, self.tabs.height() - self.web.height()) if self.web.height() > 0 else 4
            height = int(self.web.page().contentsSize().height() * self.web.zoomFactor()) + frame
        else:
            document = self.text.document()
            height = document.lineCount() * self.text.fontMetrics().lineSpacing() + 24
        height = int(min(max(height, 80), 20000))
        # Écart de plus de 2 px seulement : avec la mise à l’échelle de Windows, chaque arrondi ajoute une fraction de
        # pixel à la page (au moins aussi haute que sa vue) et la ferait grandir pas à pas, sans fin.
        if abs(height - self.tabs.maximumHeight()) > 2 or self.tabs.minimumHeight() != self.tabs.maximumHeight():
            self.tabs.setMinimumHeight(height)
            self.tabs.setMaximumHeight(height)
        if getattr(self, 'reveal_compose', False) and self.inline_compose is not None:
            self.reveal_timer.start()  # La page grandit en plusieurs fois : on descend quand elle est stable.

    def eventFilter(self, watched, event):
        """Molette au-dessus du message pendant une réponse intégrée : tout le volet défile."""
        from PySide6.QtCore import QEvent
        if not self.disposed and event.type() == QEvent.Wheel and getattr(self, 'compose_scroll', None) is not None:
            bar = self.compose_scroll.verticalScrollBar()
            bar.setValue(bar.value() - event.angleDelta().y() // 120 * bar.singleStep() * 3 - event.pixelDelta().y())
            return True
        return super().eventFilter(watched, event)

    def release_compose(self, window):
        """Rédaction fermée ou ouverte dans une fenêtre : le message reprend toute la place."""
        if self.inline_compose is window:
            self.inline_compose = None
        scroll = getattr(self, 'compose_scroll', None)
        if scroll is not None and isValid(scroll):
            layout = self.layout()
            layout.insertWidget(layout.indexOf(scroll), self.message_card, 1)  # Le message reprend sa place.
            if isValid(window) and window.parent() is scroll.widget():
                window.hide()
                window.setParent(self)  # Gardé en vie : la fenêtre principale peut encore l’ouvrir à part.
            layout.removeWidget(scroll)
            scroll.deleteLater()
        self.compose_scroll = None
        self.follow_wheel(False)
        if isValid(window):
            window.setMinimumHeight(0)
        self.tabs.setMinimumHeight(180)
        self.tabs.setMaximumHeight(16777215)
        self.reply_bar.show()
        if self.mail is not None and self.inline_compose is None:
            self.message_card.show()
            self.thread_card.setVisible(self.thread_current >= 0)
            self.thread_after_card.setVisible(self.thread_current >= 0 and self.thread_after.count() > 0)

    def close_compose(self):
        """Autre message affiché : la réponse en cours est fermée, son brouillon enregistré (comme Outlook)."""
        if self.inline_compose is not None and isValid(self.inline_compose):
            self.inline_compose.close()

    def clear(self, message=None, keep_thread=False):
        message = tr('Sélectionnez un message pour le lire.') if message is None else message
        self.close_compose()
        if not keep_thread:
            self.set_thread([])
        self.mail = None
        self.preview_revision += 1
        self.interceptor.remote = False
        self.web.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, False)
        self.web.stop()
        self.web.setHtml('')
        self.document.content = b''
        self.headers.clear()
        self.headers.hide()
        self.subject_card.hide()
        self.message_card.hide()
        self.details_action.setChecked(False)
        self.metadata.hide()
        self.subject.clear()
        self.subject.hide()
        self.empty_message.setText(message)
        self.empty_message.show()
        self.tabs.hide()
        self.remote_banner.hide()
        self.danger_banner.hide()
        self.unsubscribe_banner.hide()
        self.invite = None
        self.invite_card.hide()
        self.attachment_title.hide()
        self.attachment_section.hide()
        self.attachments.hide()
        self.save_button.hide()
        self.save_all_button.hide()
        self.preview_button.hide()
        self.text.clear()
        self.attachments.clear()
        self.images.setEnabled(False)
        self.images.setText(tr('Afficher les images'))
        self.save_button.setEnabled(False)

    def display(self, mail: Mail, keep_thread=False):
        self.clear(keep_thread=keep_thread)
        self.mail = mail
        self.subject_card.show()
        self.message_card.show()
        self.metadata.show()
        self.subject.show()
        self.subject.setText(subject_text(mail.subject))
        self.subject.setToolTip(safe_rich(mail.subject))
        self.fit_subject()
        name,address = parseaddr(mail.sender)
        self.sender_name.setText(name or address or mail.sender)
        self.sender_name.setToolTip(safe_rich(mail.sender))
        self.sender_address.setText(address if name else '')
        self.sender_address.setToolTip(safe_rich(address))
        self.sender_address.setVisible(bool(name and address))
        from mailclient.ui.components import avatar
        initials, color = avatar(mail.sender)
        self.avatar.setText(initials)
        self.avatar.setStyleSheet(f'background: {color}; color: #FFFFFF;')  # Même couleur que dans la liste.
        self.recipient_summary.setText(tr('À : ')+mail.recipients)
        self.recipient_summary.setToolTip(safe_rich(tr('À : ')+mail.recipients+(tr('\nCc : ')+mail.cc if mail.cc else '')))
        try:
            date = parsedate_to_datetime(mail.date).astimezone().strftime('%d/%m/%Y %H:%M')
        except (TypeError,ValueError,OverflowError):
            date = mail.date
        self.date_label.setText(date)
        self.date_label.setToolTip(safe_rich(mail.date))
        self.empty_message.hide()
        self.tabs.show()
        self.has_remote_images = RemoteImages(safe_document(mail,True,self.dark)).found if mail.html else False
        self.remote_banner.setVisible(self.has_remote_images)
        self.danger_banner.setVisible(any(dangerous_filename(a.name) for a in mail.attachments))
        self.unsubscribe_banner.setVisible(bool(unsubscribe_options(mail.list_unsubscribe, mail.list_unsubscribe_post)))
        self.show_invite(mail)
        self.attachment_title.setVisible(bool(mail.attachments))
        self.attachments.hide()
        self.save_button.setVisible(bool(mail.attachments))
        self.save_all_button.setVisible(len(mail.attachments) > 1)
        self.preview_button.setVisible(bool(mail.attachments))
        self.update_preview_button(self.attachments.currentRow())
        self.attachment_section.setVisible(bool(mail.attachments))
        self.attachment_title.setText(tr('Pièces jointes · {valeur}').format(valeur=len(mail.attachments)))
        from email.utils import getaddresses
        others = [a for _, a in getaddresses([mail.recipients, mail.cc]) if a]
        self.bottom_buttons['reply_all'].setVisible(len(others) > 1)  # Comme Outlook : seulement s’il y a d’autres destinataires.
        self.attachment_title.setChecked(False)
        cc = f'\nCc : {mail.cc}' if mail.cc else ''
        self.headers.setText(tr('De : {sender}\nÀ : {recipients}{cc}\nDate : {date}').format(sender=mail.sender, recipients=mail.recipients, cc=cc, date=mail.date))
        self.text.setPlainText(mail.text or tr('Ce message ne contient pas de version texte brut. Consultez l’onglet HTML sécurisé.'))
        self.tabs.setCurrentIndex(0 if mail.html else 1)
        self.images.setEnabled(self.has_remote_images)
        self.update_paper_button()
        self.render_html()
        for attachment in mail.attachments:
            item = QListWidgetItem(f'{attachment.name}\n{human_size(len(attachment.data))}')
            item.setToolTip(safe_rich(attachment.name))
            item.setIcon(icon('shield-alert' if dangerous_filename(attachment.name) else 'file-text',self.theme.colors['muted'],48))
            self.attachments.addItem(item)
        if mail.attachments:
            self.attachments.setCurrentRow(0)
            revision = self.preview_revision
            def done(previews):
                if not isValid(self) or self.disposed or revision != self.preview_revision:
                    return
                for index,image,description in previews:
                    item = self.attachments.item(index)
                    if not image.isNull():
                        item.setIcon(QIcon(QPixmap.fromImage(image)))
                        item.setData(Qt.UserRole,True)
                    if description:
                        item.setToolTip(safe_rich(mail.attachments[index].name + '\n' + description))
            self.preview_runner.run(lambda:[(i,*thumbnail(a)) for i,a in enumerate(mail.attachments)],done,lambda error:None)

    def show_images(self):
        if self.mail is None:
            return
        self.interceptor.remote = True
        self.web.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
        self.render_html(True)
        self.remote_banner.hide()
        self.images.setEnabled(False)

    def paper(self):
        """'light' : message mis en forme sur une page blanche (par défaut, comme Outlook, même en thème sombre) ;
        'dark' : page assombrie (bouton lune) ; 'theme' : texte simple aux couleurs de Sirro Mail."""
        if self.mail is None or not (self.mail.html or '').strip():
            return 'theme'
        return 'dark' if self.dark and self.dark_messages else 'light'

    def render_html(self, remote=False):
        paper = self.paper()
        document = safe_document(self.mail, remote, self.dark and paper == 'theme')
        # Habillage du document assaini : la page du message, posée sur le fond du lecteur ; les styles du mail
        # (déjà filtrés) s’appliquent dans la page.
        colors = self.theme.colors
        page_color, text_color = ('#ffffff', '#202124') if paper != 'theme' else (colors['surface'], colors['text'])
        reading_style = ('<style>html{background:'+colors['surface']+';padding:4px 0}body{box-sizing:border-box;'
            'font-family:"Segoe UI",sans-serif;font-size:15px;line-height:1.5;max-width:920px;'
            'margin:0 auto;padding:22px 26px;border-radius:10px;color:'+text_color+';background:'+page_color+';'
            + ('border:1px solid '+colors['border']+';' if paper != 'theme' else '') + '}'
            'p{margin:0 0 14px}h1,h2,h3{line-height:1.3}a{color:#0b57d0}'
            '@media(max-width:540px){body{padding:14px 10px}}'
            # Page assombrie : couleurs inversées, images et vidéos remises à l’endroit (méthode des webmails).
            + ('html{filter:invert(0.9) hue-rotate(180deg);background:#ffffff}img,video{filter:invert(1) hue-rotate(180deg)}'
               if paper == 'dark' else '') + '</style>')
        document = document.replace('</head>',reading_style+'</head>')
        self.link_texts = LinkTexts(document).texts
        self.document.content = document.encode('utf-8')
        self.generation += 1
        self.web.load(QUrl(f'smail://message/current?v={self.generation}'))

    def set_dark(self, dark):
        self.dark = dark
        if self.disposed:
            return
        self.layout().setContentsMargins(0,0,0,0)
        self.update_paper_button()
        if self.mail is not None:
            self.render_html(self.interceptor.remote)

    def update_paper_button(self):
        """Soleil / lune visible en thème sombre, pour un message mis en forme seulement."""
        if self.store is not None:
            self.dark_messages = bool(self.store.setting('reader_dark_messages', False))
        visible = self.dark and self.mail is not None and bool((self.mail.html or '').strip())
        self.paper_button.setVisible(visible)
        self.paper_button.icon_name = 'moon' if not self.dark_messages else 'sun'
        self.paper_button.refresh()
        self.paper_button.setToolTip(tr('Afficher le message sur fond clair') if self.dark_messages else
                                     tr('Afficher le message sur fond sombre'))
        self.paper_button.setAccessibleName(self.paper_button.toolTip())

    def toggle_paper(self):
        self.dark_messages = not self.dark_messages
        if self.store is not None:
            self.store.set_setting('reader_dark_messages', self.dark_messages)
        self.update_paper_button()
        if self.mail is not None:
            self.render_html(self.interceptor.remote)

    def wheel_targets(self):
        """Widgets qui reçoivent la molette au-dessus du message : la vue web, son widget de rendu (créé par
        WebEngine après l’affichage) et le texte brut."""
        targets = [self.web, self.text.viewport()]
        if self.web.focusProxy() is not None:
            targets.append(self.web.focusProxy())
        return targets

    def follow_wheel(self, enabled):
        """Molette transmise au défilement du volet, seulement pendant une réponse intégrée : aucun filtre Python ne
        reste installé sur WebEngine en dehors (sa destruction pourrait l’appeler sur un objet en cours de destruction)."""
        if self.disposed:
            return
        for target in self.wheel_targets():
            if isValid(target):
                (target.installEventFilter if enabled else target.removeEventFilter)(self)

    def link_hovered(self, url):
        """Adresse réelle d’un lien au survol (le texte affiché peut mentir)."""
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QToolTip
        if url:
            QToolTip.showText(QCursor.pos(), url, self.web)
        else:
            QToolTip.hideText()

    def open_link(self, url):
        """Lien cliqué : mailto: ouvre une rédaction préremplie ; http(s) s’ouvre dans le navigateur, après
        confirmation si le texte du lien annonce un autre site que sa vraie destination."""
        from PySide6.QtGui import QDesktopServices
        text = url.toString()
        if url.scheme().lower() == 'mailto':
            self.mailtoRequested.emit(text)
            return
        shown = misleading(text, self.link_texts.get(text, []) or self.link_texts.get(url.toString(QUrl.FullyEncoded), []))
        if shown:
            box = QMessageBox(QMessageBox.Warning, tr('Lien trompeur'),
                              tr('Ce lien affiche « {shown} » mais mène à :\n\n{target}\n\nC’est souvent le signe d’une tentative '
                                 'd’hameçonnage. Ouvrir quand même ?').format(shown=shown, target=text),
                              QMessageBox.Open | QMessageBox.Cancel, self)
            box.setTextFormat(Qt.PlainText)
            box.setDefaultButton(QMessageBox.Cancel)
            if box.exec() != QMessageBox.Open:
                return
        QDesktopServices.openUrl(url)

    def show_invite(self, mail):
        from mailclient.core import invite as invites
        self.invite, self.invite_attachment = invites.find(mail)
        if self.invite is None:
            self.invite_card.hide()
            return
        invite = self.invite
        title = invite.summary or tr('Invitation')
        self.invite_title.setText((tr('Événement annulé : ') if invite.cancelled else tr('Invitation : ')) + title)
        details = [invites.when(invite)]
        if invite.location:
            details.append(tr('Lieu : ') + invite.location)
        if invite.organizer:
            details.append(tr('Organisateur : ') + (f'{invite.organizer_name} <{invite.organizer}>' if invite.organizer_name else invite.organizer))
        self.invite_details.setText('\n'.join(details))
        for button in self.invite_buttons.values():
            button.setVisible(invite.answerable)
            button.setEnabled(True)
        self.invite_card.show()

    def invite_answered(self, label_text):
        """Après l’envoi : la réponse donnée remplace les boutons."""
        for button in self.invite_buttons.values():
            button.hide()
        self.invite_details.setText(self.invite_details.text() + tr('\nVotre réponse « {label_text} » a été envoyée.').format(label_text=label_text))

    def update_preview_button(self, row):
        from mailclient.ui.attachment_preview import preview_kind
        attachments = self.mail.attachments if self.mail else []
        possible = 0 <= row < len(attachments) and preview_kind(attachments[row]) is not None
        self.preview_button.setEnabled(possible)
        self.preview_button.setToolTip(tr('Aperçu de la pièce jointe sélectionnée (double-clic)') if possible or row < 0 else
                                       tr('Aperçu indisponible pour ce type de fichier : utilisez « Enregistrer… ».'))

    def preview_attachment(self):
        from mailclient.ui.attachment_preview import AttachmentPreview, preview_kind
        row = self.attachments.currentRow()
        if self.mail is None or not 0 <= row < len(self.mail.attachments):
            return
        attachment = self.mail.attachments[row]
        if preview_kind(attachment) is None:
            return
        self.preview_dialog = AttachmentPreview(attachment, self.save_attachment, self)
        self.preview_dialog.open()

    def print_message(self):
        if self.mail is None:
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(self.mail.subject or tr('Message'))
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle(tr('Imprimer le message'))
        if dialog.exec():
            print_document(self.mail).print_(printer)

    def save_all_attachments(self, folder=None):
        """Toutes les pièces jointes dans un dossier : noms assainis, rien d’écrasé, fichiers dangereux sur accord."""
        from mailclient.core.parser import safe_filename
        if self.mail is None or not self.mail.attachments:
            return
        folder = folder or QFileDialog.getExistingDirectory(self, tr('Enregistrer toutes les pièces jointes dans…'))
        if not folder:
            return
        attachments = list(self.mail.attachments)
        risky = [a.name for a in attachments if dangerous_filename(a.name)]
        if risky and QMessageBox.warning(
                self, tr('Fichiers potentiellement dangereux'),
                tr('Ces fichiers peuvent exécuter du code : ') + ', '.join(risky) + tr('.\n\nLes enregistrer aussi ? '
                '(Ils ne seront pas ouverts par Sirro Mail.) « Non » enregistre seulement les autres.'),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            attachments = [a for a in attachments if not dangerous_filename(a.name)]
        saved, failed = 0, []
        for attachment in attachments:
            name = safe_filename(attachment.name) or 'piece-jointe'
            target, number = Path(folder) / name, 2
            while target.exists():  # Jamais d’écrasement : « rapport (2).pdf ».
                target = Path(folder) / f'{Path(name).stem} ({number}){Path(name).suffix}'
                number += 1
            destination = QSaveFile(str(target))
            if destination.open(QIODevice.WriteOnly) and destination.write(attachment.data) == len(attachment.data) \
                    and destination.commit():
                mark_from_internet(target)
                saved += 1
            else:
                destination.cancelWriting()
                failed.append(attachment.name)
        message = tr('{saved} pièce{valeur} jointe{valeur} enregistrée{valeur} dans {folder}.').format(saved=saved, valeur="s" if saved > 1 else "", folder=folder)
        if failed:
            message += '\n\n' + tr('Échec pour : ') + ', '.join(failed)
        QMessageBox.information(self, tr('Pièces jointes'), safe_rich(message))  # Noms choisis par l’expéditeur.
        return saved

    def save_attachment(self):
        row = self.attachments.currentRow()
        if self.mail is None or row < 0:
            return
        attachment = self.mail.attachments[row]
        path, _ = QFileDialog.getSaveFileName(self, tr('Enregistrer une pièce jointe'), attachment.name)
        if not path:
            return
        if dangerous_filename(attachment.name) or dangerous_filename(Path(path).name):
            result = QMessageBox.warning(self, tr('Fichier potentiellement dangereux'),
                tr('Ce fichier peut exécuter du code. Enregistrez-le uniquement si vous faites confiance à son origine. Il ne sera pas ouvert par Sirro Mail.'),
                QMessageBox.Save | QMessageBox.Cancel, QMessageBox.Cancel)
            if result != QMessageBox.Save:
                return
        destination = QSaveFile(path)
        if not destination.open(QIODevice.WriteOnly):
            QMessageBox.critical(self, tr('Enregistrement impossible'), tr('Impossible d’écrire à cet emplacement.'))
            return
        if destination.write(attachment.data) != len(attachment.data) or not destination.commit():
            destination.cancelWriting()
            QMessageBox.critical(self, tr('Enregistrement impossible'), tr('Le fichier n’a pas pu être enregistré intégralement.'))
            return
        mark_from_internet(path)
