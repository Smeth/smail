"""Rédaction en texte enrichi : éditeur, barre de mise en forme et conversion vers un HTML d’e-mail minimal.

Le HTML envoyé n’est jamais celui de Qt (toHtml), verbeux et chargé de styles : il est reconstruit
à partir du document, avec un ensemble fermé de balises (div, br, b, i, u, s, span, a, ul, ol, li, h1-h3) et de
styles (police, taille, couleur, surlignage, alignement, retrait), chacun produit ici à partir de valeurs vérifiées.
Chaque texte est échappé et seuls les liens http, https et mailto sont conservés.
"""
from mailclient.i18n import tr, N_
import html
import re
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import (QFont, QKeySequence, QPalette, QShortcut, QTextCharFormat, QTextCursor, QTextDocument,
                           QTextFormat, QTextListFormat)
from PySide6.QtWidgets import QApplication, QHBoxLayout, QInputDialog, QMessageBox, QTextEdit, QWidget
from mailclient.ui.components import Button

SAFE_LINK = re.compile(r'^(?:https?://[^\s<>"]+|mailto:[^\s<>"]+)$', re.IGNORECASE)
ORDERED = {QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListLowerAlpha, QTextListFormat.Style.ListUpperAlpha,
           QTextListFormat.Style.ListLowerRoman, QTextListFormat.Style.ListUpperRoman}
from mailclient.core.quote import EMAIL_BODY  # noqa: E402  (même enveloppe pour la réponse et la citation)


def family_of(fmt) -> str:
    """Police choisie pour ce texte (vide : celle par défaut), réduite aux caractères d’un nom de police."""
    if not fmt.hasProperty(QTextFormat.Property.FontFamilies):
        return ''
    families = fmt.fontFamilies() or []
    return re.sub(r'[^\w \-]', '', str(families[0]))[:60].strip() if families else ''


def char_styles(fmt, link=False) -> list[str]:
    """Styles CSS d’un fragment : police, taille, couleur et surlignage choisis dans l’éditeur."""
    styles = []
    family = family_of(fmt)
    if family:
        styles.append(f"font-family: '{family}', sans-serif")
    if fmt.hasProperty(QTextFormat.Property.FontPointSize) and 4 <= fmt.fontPointSize() <= 96:
        styles.append(f'font-size: {fmt.fontPointSize():g}pt')
    if fmt.hasProperty(QTextFormat.Property.ForegroundBrush) and not link:  # Liens : couleur du lecteur.
        color = fmt.foreground().color()
        if color.isValid() and color.alpha():
            styles.append(f'color: {color.name()}')
    if fmt.hasProperty(QTextFormat.Property.BackgroundBrush):
        color = fmt.background().color()
        if color.isValid() and color.alpha():
            styles.append(f'background-color: {color.name()}')
    return styles


def block_styles(block) -> list[str]:
    """Alignement et retrait d’un paragraphe."""
    styles, block_format = [], block.blockFormat()
    alignment = block_format.alignment()
    for flag, value in ((Qt.AlignHCenter, 'center'), (Qt.AlignRight, 'right'), (Qt.AlignJustify, 'justify')):
        if alignment & flag:
            styles.append(f'text-align: {value}')
            break
    if block_format.indent() and not block.textList():
        styles.append(f'margin-left: {min(block_format.indent(), 10) * 40}px')
    return styles


def _inline(block, styles=True):
    """(HTML, texte) d’un paragraphe ; retours à la ligne (Maj+Entrée) conservés, objets (images) ignorés."""
    parts_html, parts_text = [], []
    it = block.begin()
    while not it.atEnd():
        fragment = it.fragment()
        it += 1
        if not fragment.isValid():
            continue
        raw = fragment.text().replace('￼', '')
        if not raw:
            continue
        fmt = fragment.charFormat()
        piece = html.escape(raw, quote=False).replace(' ', '<br>')
        text = raw.replace(' ', '\n')
        href = fmt.anchorHref().strip() if fmt.isAnchor() else ''
        if fmt.fontStrikeOut():
            piece = f'<s>{piece}</s>'
        if fmt.fontUnderline() and not href:
            piece = f'<u>{piece}</u>'
        if fmt.fontItalic():
            piece = f'<i>{piece}</i>'
        if fmt.fontWeight() >= QFont.Weight.DemiBold.value:
            piece = f'<b>{piece}</b>'
        chosen = char_styles(fmt, link=bool(href)) if styles else []
        if chosen:
            piece = f'<span style="{html.escape("; ".join(chosen), quote=True)}">{piece}</span>'
        if href and SAFE_LINK.match(href):
            piece = f'<a href="{html.escape(href, quote=True)}">{piece}</a>'
            if raw.strip() != href and raw.strip() != href.removeprefix('mailto:'):
                text = f'{raw} ({href.removeprefix("mailto:")})'
        parts_html.append(piece)
        parts_text.append(text)
    return ''.join(parts_html), ''.join(parts_text)


def render(document: QTextDocument, styles: bool = True) -> tuple[str, str]:
    """(fragment HTML d’e-mail, texte brut équivalent) d’un document Qt ; styles=False : sans police, taille,
    couleur ni alignement (texte collé d’une page web)."""
    out_html, out_text = [], []
    current = None  # (index de liste, balise)
    block = document.begin()
    while block.isValid():
        text_list = block.textList()
        key = (text_list.objectIndex(), 'ol' if text_list.format().style() in ORDERED else 'ul') if text_list else None
        if current and key != current:
            out_html.append(f'</{current[1]}>')
            current = None
        if key and not current:
            out_html.append(f'<{key[1]} style="margin: 4px 0 4px 22px; padding: 0;">')
            current = key
        inline_html, inline_text = _inline(block, styles)
        level = block.blockFormat().headingLevel()
        paragraph = block_styles(block) if styles else []
        attribute = f' style="{html.escape("; ".join(paragraph), quote=True)}"' if paragraph else ''
        if key:
            out_html.append(f'<li{attribute}>{inline_html or "<br>"}</li>')
            marker = f'{text_list.itemNumber(block) + 1}. ' if key[1] == 'ol' else '• '
            out_text.append(marker + inline_text)
        elif 1 <= level <= 3:
            out_html.append(f'<h{level}{attribute}>{inline_html}</h{level}>')
            out_text.append(inline_text)
        else:
            out_html.append(f'<div{attribute}>{inline_html or "<br>"}</div>')
            out_text.append(inline_text)
        block = block.next()
    if current:
        out_html.append(f'</{current[1]}>')
    return ''.join(out_html), '\n'.join(out_text)


def has_formatting(document: QTextDocument) -> bool:
    """Vrai si le document contient une mise en forme : gras, italique, souligné, barré, lien, liste, titre, police,
    taille, couleur, surlignage, alignement ou retrait."""
    block = document.begin()
    while block.isValid():
        if block.textList() or block.blockFormat().headingLevel() or block_styles(block):
            return True
        it = block.begin()
        while not it.atEnd():
            fmt = it.fragment().charFormat()
            it += 1
            if (fmt.fontWeight() >= QFont.Weight.DemiBold.value or fmt.fontItalic() or fmt.fontUnderline() or fmt.isAnchor()
                    or fmt.fontStrikeOut() or char_styles(fmt)):
                return True
        block = block.next()
    return False


def email_html(fragment: str) -> str:
    return EMAIL_BODY.format(fragment)


def clean_qt_html(source: str, keep_styles: bool = False) -> str:
    """Réduit un HTML au sous-ensemble d’e-mail de Sirro Mail. Texte collé : gras, italique, listes, liens
    seulement (couleurs et tailles d’une page web, souvent illisibles dans un e-mail, sont écartées) ;
    keep_styles : police, taille, couleur et alignement gardés (brouillon repris du serveur)."""
    document = QTextDocument()
    document.setHtml(source)
    return render(document, keep_styles)[0]


class RichTextEdit(QTextEdit):
    """Éditeur enrichi ; fichiers et images collés ou déposés deviennent des pièces jointes si autorisé."""

    def loadResource(self, kind, url):
        from mailclient.ui.components import safe_resource
        return safe_resource(kind, url)  # Brouillon ou HTML restauré : aucune ressource externe.
    pathsAdded = Signal(list)
    imageAdded = Signal(object)

    def __init__(self, attachments=True, parent=None):
        super().__init__(parent)
        self.attachments_allowed = attachments
        self.setAcceptRichText(True)
        self.document().setDocumentMargin(6)
        self.apply_link_color()

    def contextMenuEvent(self, event):
        """Clic droit : suggestions du correcteur d’orthographe en tête du menu habituel, s’il est activé."""
        if getattr(self, 'speller', None) is not None:
            from mailclient.ui.spelling import context_menu
            context_menu(self, event)
        else:
            super().contextMenuEvent(event)

    def apply_link_color(self):
        """Liens dans la couleur d’accent du thème (la palette Qt par défaut est peu lisible sur nos fonds)."""
        # Seule la couleur des liens est fixée : copier toute la palette figerait le fond et le texte du thème du
        # moment (zone de saisie restée blanche après un passage au thème sombre).
        palette = QPalette()
        palette.setColor(QPalette.Link, QApplication.palette().color(QPalette.Highlight))
        self.setPalette(palette)

    def setHtml(self, text):
        super().setHtml(text)
        self.normalize_links()

    def insert_html(self, cursor, text):
        cursor.insertHtml(text)
        self.normalize_links()

    def normalize_links(self):
        """Liens dans la couleur d’accent du thème : Qt fige à l’import une couleur peu lisible.
        Affichage seulement : le HTML envoyé est reconstruit sans couleur."""
        accent = self.palette().color(QPalette.Highlight)
        ranges, block = [], self.document().begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                it += 1
                if fragment.isValid() and fragment.charFormat().isAnchor() and fragment.charFormat().foreground().color() != accent:
                    ranges.append((fragment.position(), fragment.length(), fragment.charFormat()))
            block = block.next()
        for position, length, fmt in ranges:
            cursor = QTextCursor(self.document())
            cursor.setPosition(position)
            cursor.setPosition(position + length, QTextCursor.KeepAnchor)
            fmt.setForeground(accent)
            cursor.setCharFormat(fmt)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ApplicationPaletteChange:
            self.apply_link_color()
            self.normalize_links()

    def canInsertFromMimeData(self, source):
        from mailclient.ui.attachment_widgets import local_paths
        if local_paths(source) or source.hasImage():
            return self.attachments_allowed  # Signature : ni fichier, ni chemin collé comme texte.
        return source.hasText() or source.hasHtml()

    def insertFromMimeData(self, source):
        from mailclient.ui.attachment_widgets import local_paths, clipboard_image
        if not self.attachments_allowed and (local_paths(source) or source.hasImage()):
            return
        if self.attachments_allowed:
            paths = local_paths(source)
            if paths:
                self.pathsAdded.emit(paths)
                return
            if source.hasImage():
                image = clipboard_image(source)
                if not image.isNull():
                    self.imageAdded.emit(image)
                return
        if source.hasHtml():
            # Mise en forme utile conservée ; styles, images distantes et scripts du contenu collé écartés.
            self.insert_html(self.textCursor(), clean_qt_html(source.html()))
        elif source.hasText():
            self.textCursor().insertText(source.text())

    def mail_parts(self) -> tuple[str, str]:
        """(HTML d’e-mail complet ou vide si aucune mise en forme, texte brut)."""
        fragment, text = render(self.document())
        return (email_html(fragment) if has_formatting(self.document()) else ''), text


FONTS = ('Segoe UI', 'Arial', 'Calibri', 'Cambria', 'Georgia', 'Tahoma', 'Times New Roman', 'Trebuchet MS', 'Verdana',
         'Courier New')  # Présentes sur Windows et lues par toutes les messageries.
SIZES = (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48)
TEXT_COLORS = ((N_('Noir'), '#000000'), (N_('Gris'), '#595959'), (N_('Rouge'), '#c00000'), (N_('Orange'), '#e36c09'),
               (N_('Vert'), '#00803c'), (N_('Bleu'), '#0b57d0'), (N_('Bleu foncé'), '#1f3864'), (N_('Violet'), '#7030a0'))
HIGHLIGHTS = ((N_('Jaune'), '#ffff00'), (N_('Vert clair'), '#b6f2a8'), (N_('Turquoise'), '#9ff3f6'), (N_('Rose'), '#ffc4e1'),
              (N_('Orange clair'), '#ffd8a8'), (N_('Gris clair'), '#e2e2e2'))


def drawn_icon(kind: str, color: str, swatch: str = '') -> 'QIcon':
    """Icônes de mise en forme au trait de la famille Lucide (barré, couleur, surlignage, alignements, retrait) ;
    pour la couleur et le surlignage, une barre montre la teinte choisie."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(40 / 24, 40 / 24)  # Grille de 24, comme les icônes SVG du projet.
    pen = QPen(QColor(color), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    if kind == 'strike':
        path = QPainterPath()
        path.moveTo(16, 4); path.lineTo(10, 4); path.cubicTo(7, 4, 6, 6.5, 6.5, 8); path.lineTo(8.5, 10.5)
        path.moveTo(14, 12); path.cubicTo(18, 13.5, 17.5, 20, 12, 20); path.lineTo(7, 20)
        painter.drawPath(path)
        painter.drawLine(QPointF(4, 12), QPointF(20, 12))
    elif kind in ('color', 'highlight'):
        if kind == 'color':
            path = QPainterPath()
            path.moveTo(6.5, 16); path.lineTo(12, 3); path.lineTo(17.5, 16)
            path.moveTo(8.5, 11.5); path.lineTo(15.5, 11.5)
            painter.drawPath(path)
        else:
            path = QPainterPath()
            path.moveTo(9, 11); path.lineTo(5, 15); path.lineTo(5, 17); path.lineTo(9, 17); path.lineTo(13, 13)
            path.moveTo(9, 11); path.lineTo(15, 5); path.lineTo(19, 9); path.lineTo(13, 13); path.closeSubpath()
            painter.drawPath(path)
        painter.setPen(QPen(QColor(color), 1))
        painter.setBrush(QColor(swatch or color))
        painter.drawRoundedRect(QRectF(3, 19.5, 18, 3.5), 1, 1)
    elif kind.startswith('align'):
        lines = {'align-left': ((3, 21), (3, 15), (3, 21), (3, 17)), 'align-center': ((3, 21), (6, 18), (3, 21), (7, 17)),
                 'align-right': ((3, 21), (9, 21), (3, 21), (7, 21)), 'align-justify': ((3, 21), (3, 21), (3, 21), (3, 21))}[kind]
        for y, (x1, x2) in zip((5, 10, 15, 20), lines):
            painter.drawLine(QPointF(x1, y), QPointF(x2, y))
    elif kind in ('indent', 'outdent'):
        for y, x1 in ((5, 3), (10, 11), (15, 11), (20, 3)):
            painter.drawLine(QPointF(x1, y), QPointF(21, y))
        arrow = QPainterPath()
        if kind == 'indent':
            arrow.moveTo(3, 9); arrow.lineTo(6.5, 12.5); arrow.lineTo(3, 16)
        else:
            arrow.moveTo(7, 9); arrow.lineTo(3.5, 12.5); arrow.lineTo(7, 16)
        painter.drawPath(arrow)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


class FormatBar(QWidget):
    """Mise en forme d’un RichTextEdit, comme dans Outlook : police, taille, gras, italique, souligné, barré, couleur,
    surlignage, listes, alignement et retrait, lien, effacement."""
    def __init__(self, editor: RichTextEdit, theme, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QComboBox, QMenu
        self.editor, self.theme = editor, theme
        self.text_color, self.highlight = '#c00000', '#ffff00'  # Dernières teintes choisies, rappelées par l’icône.
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.buttons = {}
        self.font_box = QComboBox()
        self.font_box.setAccessibleName(tr('Police'))
        self.font_box.setToolTip(tr('Police'))
        self.font_box.addItem(tr('Police par défaut'), '')
        for family in FONTS:
            self.font_box.addItem(family, family)
            self.font_box.setItemData(self.font_box.count() - 1, QFont(family), Qt.FontRole)
        self.size_box = QComboBox()
        self.size_box.setAccessibleName(tr('Taille du texte'))
        self.size_box.setToolTip(tr('Taille du texte (Ctrl+Maj+> / Ctrl+Maj+<)'))
        for size in SIZES:
            self.size_box.addItem(str(size), float(size))
        for box, length in ((self.font_box, 10), (self.size_box, 3)):
            box.setFocusPolicy(Qt.NoFocus)  # Le curseur reste dans le texte.
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(length)
            row.addWidget(box)
        self.font_box.activated.connect(lambda index: self.set_family(self.font_box.itemData(index)))
        self.size_box.activated.connect(lambda index: self.set_size(self.size_box.itemData(index)))
        row.addSpacing(6)

        def add(key, icon_name, tooltip, shortcut='', checkable=False):
            hint = f' ({QKeySequence(shortcut).toString(QKeySequence.NativeText)})' if shortcut else ''
            button = Button('', theme, icon_name, tooltip=tr(tooltip) + hint)
            button.setAccessibleName(tr(tooltip))
            button.setFixedSize(30, 30)
            button.setMinimumHeight(30)
            button.setFocusPolicy(Qt.NoFocus)
            button.setCheckable(checkable)
            if shortcut:
                key_shortcut = QShortcut(QKeySequence(shortcut), editor)
                key_shortcut.setContext(Qt.WidgetShortcut)
                key_shortcut.activated.connect(lambda k=key: self.apply(k))
            row.addWidget(button)
            self.buttons[key] = button
            return button

        for key, icon_name, tooltip, shortcut in (('bold', 'bold', N_('Gras'), 'Ctrl+B'), ('italic', 'italic', N_('Italique'), 'Ctrl+I'),
                                                  ('underline', 'underline', N_('Souligné'), 'Ctrl+U'), ('strike', None, N_('Barré'), '')):
            add(key, icon_name, tooltip, shortcut, True).clicked.connect(lambda checked=False, k=key: self.apply(k))
        self.color_menu = QMenu(self)
        self.highlight_menu = QMenu(self)
        add('color', None, N_('Couleur du texte')).setMenu(self.color_menu)
        add('highlight', None, N_('Surlignage')).setMenu(self.highlight_menu)
        row.addSpacing(6)
        for key, icon_name, tooltip, shortcut in (('bullets', 'list', N_('Liste à puces'), 'Ctrl+Shift+8'),
                                                  ('numbers', 'list-ordered', N_('Liste numérotée'), 'Ctrl+Shift+7')):
            add(key, icon_name, tooltip, shortcut, True).clicked.connect(lambda checked=False, k=key: self.apply(k))
        self.paragraph_menu = QMenu(self)
        self.alignment_actions = {}
        for key, title, alignment in (('align-left', N_('Aligner à gauche'), Qt.AlignLeft), ('align-center', N_('Centrer'), Qt.AlignHCenter),
                                      ('align-right', N_('Aligner à droite'), Qt.AlignRight), ('align-justify', N_('Justifier'), Qt.AlignJustify)):
            action = self.paragraph_menu.addAction(tr(title), lambda a=alignment: self.set_alignment(a))
            action.setCheckable(True)
            self.alignment_actions[key] = (action, alignment)
        self.paragraph_menu.addSeparator()
        self.indent_action = self.paragraph_menu.addAction(tr('Augmenter le retrait'), lambda: self.change_indent(1))
        self.outdent_action = self.paragraph_menu.addAction(tr('Diminuer le retrait'), lambda: self.change_indent(-1))
        add('paragraph', None, N_('Alignement et retrait')).setMenu(self.paragraph_menu)
        row.addSpacing(6)
        for key, icon_name, tooltip, shortcut in (('link', 'link', N_('Insérer un lien'), 'Ctrl+Shift+K'),
                                                  ('clear', 'remove-formatting', N_('Effacer la mise en forme'), 'Ctrl+Space')):
            add(key, icon_name, tooltip, shortcut).clicked.connect(lambda checked=False, k=key: self.apply(k))
        for sequence, step in (('Ctrl+Shift+>', 1), ('Ctrl+]', 1), ('Ctrl+Shift+<', -1), ('Ctrl+[', -1)):
            key_shortcut = QShortcut(QKeySequence(sequence), editor)
            key_shortcut.setContext(Qt.WidgetShortcut)
            key_shortcut.activated.connect(lambda s=step: self.step_size(s))
        row.addStretch()
        self.build_color_menus()
        theme.changed.connect(self.draw_icons)
        self.draw_icons()
        editor.cursorPositionChanged.connect(self.refresh)
        editor.currentCharFormatChanged.connect(self.refresh)
        self.refresh()

    # Présentation ---------------------------------------------------------------------------------------------

    def draw_icons(self, *_):
        from PySide6.QtGui import QIcon
        text = self.theme.colors['text']
        self.buttons['strike'].setIcon(drawn_icon('strike', text))
        self.buttons['color'].setIcon(drawn_icon('color', text, self.text_color))
        self.buttons['highlight'].setIcon(drawn_icon('highlight', text, self.highlight))
        alignment = self.editor.textCursor().blockFormat().alignment()
        current = next((key for key, (_, flag) in self.alignment_actions.items() if alignment & flag and key != 'align-left'), 'align-left')
        self.buttons['paragraph'].setIcon(drawn_icon(current, text))
        for key, (action, _) in self.alignment_actions.items():
            action.setIcon(drawn_icon(key, text))
        self.indent_action.setIcon(drawn_icon('indent', text))
        self.outdent_action.setIcon(drawn_icon('outdent', text))
        for menu in (self.color_menu, self.highlight_menu):
            for action in menu.actions():
                if action.data():
                    action.setIcon(self.swatch(action.data()))
        del QIcon

    @staticmethod
    def swatch(color):
        from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor('#8a8f98'))
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(4, 4, 24, 24, 5, 5)
        painter.end()
        pixmap.setDevicePixelRatio(2)
        return QIcon(pixmap)

    def build_color_menus(self):
        self.color_menu.addAction(tr('Automatique'), lambda: self.set_color(None))
        for name, value in TEXT_COLORS:
            self.color_menu.addAction(tr(name), lambda v=value: self.set_color(v)).setData(value)
        self.color_menu.addSeparator()
        self.color_menu.addAction(tr('Autre couleur…'), lambda: self.choose_color('color'))
        self.highlight_menu.addAction(tr('Aucun surlignage'), lambda: self.set_highlight(None))
        for name, value in HIGHLIGHTS:
            self.highlight_menu.addAction(tr(name), lambda v=value: self.set_highlight(v)).setData(value)
        self.highlight_menu.addSeparator()
        self.highlight_menu.addAction(tr('Autre couleur…'), lambda: self.choose_color('highlight'))

    def refresh(self, *_):
        fmt = self.editor.currentCharFormat()
        text_list = self.editor.textCursor().currentList()
        states = dict(bold=fmt.fontWeight() >= QFont.Weight.DemiBold.value, italic=fmt.fontItalic(),
                      underline=fmt.fontUnderline() and not fmt.isAnchor(), strike=fmt.fontStrikeOut(),
                      bullets=bool(text_list) and text_list.format().style() not in ORDERED,
                      numbers=bool(text_list) and text_list.format().style() in ORDERED)
        for key, value in states.items():
            self.buttons[key].blockSignals(True)
            self.buttons[key].setChecked(value)
            self.buttons[key].blockSignals(False)
        family = family_of(fmt)
        index = self.font_box.findData(family)
        if index < 0:
            self.font_box.addItem(family, family)  # Police d’un texte collé : affichée telle quelle.
            index = self.font_box.count() - 1
        self.font_box.setCurrentIndex(index)
        size = self.current_size(fmt)
        index = self.size_box.findData(float(size))
        if index < 0:
            self.size_box.addItem(f'{size:g}', float(size))
            index = self.size_box.count() - 1
        self.size_box.setCurrentIndex(index)
        alignment = self.editor.textCursor().blockFormat().alignment()
        for key, (action, flag) in self.alignment_actions.items():
            action.setChecked(bool(alignment & flag) if key != 'align-left' else not alignment & (Qt.AlignHCenter | Qt.AlignRight | Qt.AlignJustify))
        if hasattr(self, 'indent_action'):
            self.draw_icons()

    def current_size(self, fmt) -> float:
        if fmt.hasProperty(QTextFormat.Property.FontPointSize) and fmt.fontPointSize() > 0:
            return round(fmt.fontPointSize() * 2) / 2
        from PySide6.QtGui import QFontInfo
        size = self.editor.font().pointSizeF()
        if size <= 0:  # Police du thème en pixels : taille réellement affichée, en points.
            size = QFontInfo(self.editor.font()).pointSizeF()
        return round((size if size > 0 else 10) * 2) / 2

    # Actions ---------------------------------------------------------------------------------------------------

    def apply(self, key):
        editor, cursor = self.editor, self.editor.textCursor()
        if key in {'bold', 'italic', 'underline', 'strike'}:
            current = editor.currentCharFormat()
            fmt = QTextCharFormat()
            if key == 'bold':
                fmt.setFontWeight(QFont.Weight.Normal if current.fontWeight() >= QFont.Weight.DemiBold.value else QFont.Weight.Bold)
            elif key == 'italic':
                fmt.setFontItalic(not current.fontItalic())
            elif key == 'underline':
                fmt.setFontUnderline(not current.fontUnderline())
            else:
                fmt.setFontStrikeOut(not current.fontStrikeOut())
            self.merge(cursor, fmt)
        elif key in {'bullets', 'numbers'}:
            style = QTextListFormat.Style.ListDisc if key == 'bullets' else QTextListFormat.Style.ListDecimal
            text_list = cursor.currentList()
            if text_list and (text_list.format().style() in ORDERED) == (key == 'numbers'):
                block_format = cursor.blockFormat()
                for index in reversed(range(text_list.count())):
                    item = text_list.item(index)
                    if item.position() <= cursor.selectionEnd() and item.position() + item.length() > cursor.selectionStart():
                        text_list.remove(item)
                block_format.setIndent(0)
                cursor.setBlockFormat(block_format)
            else:
                cursor.createList(style)
        elif key == 'link':
            self.insert_link(cursor)
        elif key == 'clear':
            if not cursor.hasSelection():
                cursor.select(QTextCursor.BlockUnderCursor)
            cursor.setCharFormat(QTextCharFormat())
            editor.setCurrentCharFormat(QTextCharFormat())
            if not cursor.currentList():  # Alignement et retrait du paragraphe aussi.
                block_format = cursor.blockFormat()
                block_format.setAlignment(Qt.AlignLeft)
                block_format.setIndent(0)
                cursor.mergeBlockFormat(block_format)
        editor.setFocus()
        self.refresh()

    def target(self, cursor):
        """Texte visé sans sélection : le mot entier si le curseur est à l’intérieur d’un mot (comme Word et Outlook),
        sinon rien (le réglage vaut pour le texte tapé ensuite ; juste après un mot, celui-ci ne change pas)."""
        if not cursor.hasSelection():
            block, offset = cursor.block().text(), cursor.positionInBlock()
            inside = 0 < offset < len(block) and block[offset - 1].isalnum() and block[offset].isalnum()
            if inside:
                cursor.select(QTextCursor.WordUnderCursor)
        return cursor

    def merge(self, cursor, fmt):
        cursor = self.target(cursor)
        if cursor.hasSelection():
            cursor.mergeCharFormat(fmt)
        self.editor.mergeCurrentCharFormat(fmt)

    def clear_property(self, prop):
        """Retire une propriété (police, taille, couleur…) du texte sélectionné, ou du mot sous le curseur."""
        cursor = self.target(self.editor.textCursor())
        start, end, document, ranges = cursor.selectionStart(), cursor.selectionEnd(), self.editor.document(), []
        block = document.findBlock(start)
        while block.isValid() and block.position() <= end:
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                it += 1
                low, high = max(start, fragment.position()), min(end, fragment.position() + fragment.length())
                if low < high:
                    fmt = fragment.charFormat()
                    fmt.clearProperty(prop)
                    ranges.append((low, high, fmt))
            block = block.next()
        for low, high, fmt in ranges:
            part = QTextCursor(document)
            part.setPosition(low)
            part.setPosition(high, QTextCursor.KeepAnchor)
            part.setCharFormat(fmt)
        current = self.editor.currentCharFormat()
        current.clearProperty(prop)
        self.editor.setCurrentCharFormat(current)

    def set_family(self, family):
        if family:
            fmt = QTextCharFormat()
            fmt.setFontFamilies([family])
            self.merge(self.editor.textCursor(), fmt)
        else:
            self.clear_property(QTextFormat.Property.FontFamilies)
        self.editor.setFocus()
        self.refresh()

    def set_size(self, size):
        fmt = QTextCharFormat()
        fmt.setFontPointSize(float(size))
        self.merge(self.editor.textCursor(), fmt)
        self.editor.setFocus()
        self.refresh()

    def step_size(self, step):
        """Ctrl+Maj+> / Ctrl+Maj+< : taille suivante ou précédente de la liste."""
        size = self.current_size(self.editor.currentCharFormat())
        larger = [value for value in SIZES if value > size]
        smaller = [value for value in SIZES if value < size]
        target = (larger[0] if larger else SIZES[-1]) if step > 0 else (smaller[-1] if smaller else SIZES[0])
        self.set_size(target)

    def set_color(self, color):
        from PySide6.QtGui import QColor
        if color:
            self.text_color = color
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            self.merge(self.editor.textCursor(), fmt)
        else:
            self.clear_property(QTextFormat.Property.ForegroundBrush)
        self.editor.setFocus()
        self.refresh()

    def set_highlight(self, color):
        from PySide6.QtGui import QColor
        if color:
            self.highlight = color
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(color))
            self.merge(self.editor.textCursor(), fmt)
        else:
            self.clear_property(QTextFormat.Property.BackgroundBrush)
        self.editor.setFocus()
        self.refresh()

    def choose_color(self, kind):
        from PySide6.QtWidgets import QColorDialog
        from PySide6.QtGui import QColor
        color = QColorDialog.getColor(QColor(self.text_color if kind == 'color' else self.highlight), self,
                                      tr('Couleur du texte') if kind == 'color' else tr('Surlignage'))
        if color.isValid():
            (self.set_color if kind == 'color' else self.set_highlight)(color.name())

    def set_alignment(self, alignment):
        self.editor.setAlignment(alignment)
        self.editor.setFocus()
        self.refresh()

    def change_indent(self, step):
        cursor = self.editor.textCursor()
        if cursor.currentList():  # Dans une liste, le retrait change le niveau de la liste.
            list_format = cursor.currentList().format()
            list_format.setIndent(max(1, list_format.indent() + step))
            cursor.createList(list_format) if step > 0 else cursor.currentList().setFormat(list_format)
        else:
            block_format = cursor.blockFormat()
            block_format.setIndent(max(0, min(10, block_format.indent() + step)))
            cursor.mergeBlockFormat(block_format)
        self.editor.setFocus()
        self.refresh()

    def insert_link(self, cursor):
        current = cursor.charFormat().anchorHref() if cursor.charFormat().isAnchor() else 'https://'
        url, ok = QInputDialog.getText(self, tr('Insérer un lien'), tr('Adresse (https://…, ou une adresse e-mail)'), text=current)
        url = url.strip()
        if not ok or not url or url == 'https://':
            return
        if '@' in url and '://' not in url and not url.lower().startswith('mailto:'):
            url = 'mailto:' + url
        if not SAFE_LINK.match(url):
            QMessageBox.warning(self, tr('Lien refusé'), tr('Seuls les liens https://, http:// et mailto: sont acceptés.'))
            return
        fmt = QTextCharFormat()
        fmt.setAnchor(True)
        fmt.setAnchorHref(url)
        fmt.setFontUnderline(True)
        if cursor.hasSelection():
            cursor.mergeCharFormat(fmt)
        else:
            cursor.insertText(url.removeprefix('mailto:'), fmt)
            cursor.insertText(' ', QTextCharFormat())
        self.editor.normalize_links()
