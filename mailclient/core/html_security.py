"""HTML d’un e-mail sur liste blanche : balises, attributs et propriétés CSS « style » sûres.

La mise en forme est gardée (couleurs, tailles, alignements, marges, tableaux) comme dans Outlook ; tout ce qui
pourrait charger une ressource (url(), image-set(), @import), exécuter du code (expression()) ou recouvrir
l’interface (position, z-index) est retiré. Aucune balise <style> ni feuille de style externe."""
import base64
import html
import re
from mailclient.core.parser import Mail

TAGS = {'p', 'br', 'div', 'span', 'b', 'strong', 'i', 'em', 'u', 's', 'blockquote',
        'pre', 'code', 'ul', 'ol', 'li', 'table', 'thead', 'tbody', 'tr', 'td', 'th',
        'h1', 'h2', 'h3', 'h4', 'hr', 'a', 'img',
        # Mise en page des e-mails (newsletters, messages d’Outlook) : sans risque, gardée pour l’affichage.
        'h5', 'h6', 'center', 'font', 'small', 'big', 'sub', 'sup', 'strike', 'del', 'ins', 'mark', 'abbr',
        'tfoot', 'caption', 'colgroup', 'col', 'dl', 'dt', 'dd', 'section', 'article', 'header', 'footer'}
# Propriétés CSS gardées dans l’attribut style. Absentes exprès : position, z-index, top/left (recouvrir
# l’interface), background-image, list-style-image, content, cursor, behavior, filter, transform, animation.
CSS_PROPERTIES = frozenset('''
    color background background-color opacity
    font font-family font-size font-weight font-style font-variant line-height letter-spacing word-spacing
    text-align text-decoration text-decoration-line text-decoration-color text-decoration-style text-transform
    text-indent text-overflow vertical-align white-space word-break word-wrap overflow-wrap direction
    margin margin-top margin-right margin-bottom margin-left padding padding-top padding-right padding-bottom padding-left
    border border-top border-right border-bottom border-left border-color border-style border-width border-radius
    border-top-color border-right-color border-bottom-color border-left-color border-top-style border-right-style
    border-bottom-style border-left-style border-top-width border-right-width border-bottom-width border-left-width
    border-top-left-radius border-top-right-radius border-bottom-left-radius border-bottom-right-radius
    border-collapse border-spacing table-layout caption-side empty-cells
    width min-width max-width height min-height max-height display float clear overflow overflow-x overflow-y
    list-style list-style-type list-style-position box-sizing box-shadow outline
'''.split())
CSS_FUNCTIONS = frozenset({'rgb', 'rgba', 'hsl', 'hsla', 'calc'})  # Aucune ne charge de ressource.
PRESENTATION = ['style', 'align', 'valign', 'bgcolor', 'width', 'height', 'dir', 'class']
EXECUTABLE_SUFFIXES = {'.exe', '.com', '.bat', '.cmd', '.js', '.jse', '.vbs', '.vbe',
                       '.scr', '.msi', '.msp', '.ps1', '.psm1', '.hta', '.lnk',
                       '.url', '.reg', '.pif', '.cpl', '.jar', '.wsf', '.wsh', '.svg',
                       '.py', '.pyw', '.docm', '.xlsm', '.pptm',
                       # Macros des anciens formats Office, compléments et modèles.
                       '.doc', '.dot', '.dotm', '.xls', '.xlt', '.xltm', '.xlam', '.xla', '.xll', '.ppt', '.pot', '.potm',
                       '.ppam', '.ppsm', '.sldm', '.one', '.onepkg',
                       # Images disque (contournent la marque Internet), installeurs et raccourcis Windows.
                       '.iso', '.img', '.vhd', '.vhdx', '.msix', '.msixbundle', '.appx', '.appxbundle', '.appinstaller',
                       '.application', '.appref-ms', '.gadget', '.msc', '.chm', '.hlp', '.inf', '.scf', '.sct', '.wsc',
                       '.settingcontent-ms', '.search-ms', '.searchconnector-ms', '.library-ms', '.website', '.diagcab',
                       '.cab', '.dll', '.ocx', '.sys', '.drv', '.cpl', '.ws', '.mde', '.mda', '.accde', '.ade', '.adp',
                       '.vb', '.vbscript', '.psd1', '.ps1xml', '.psc1', '.mst', '.msh', '.msh1', '.msh2', '.mshxml',
                       '.xbap', '.xnk', '.mcf', '.mam', '.maq', '.mar', '.mat', '.jnlp', '.hpj', '.shs', '.ins', '.isp'}


def mark_from_internet(path) -> None:
    """Marque Internet de Windows (Mark-of-the-Web) sur une pièce jointe enregistrée, comme Outlook et les
    navigateurs : Office l’ouvre en mode protégé et bloque ses macros, SmartScreen vérifie les programmes."""
    import os
    if os.name != 'nt':
        return
    try:
        with open(f'{path}:Zone.Identifier', 'w', encoding='ascii') as stream:
            stream.write('[ZoneTransfer]\r\nZoneId=3\r\n')
    except OSError:
        pass  # Disque sans flux NTFS (clé USB en FAT32…) : rien de plus à faire.

def dangerous_filename(name: str) -> bool:
    return any(name.lower().rstrip(' .').endswith(suffix) for suffix in EXECUTABLE_SUFFIXES)

IMAGE_TYPES = {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}


# Éléments dont le contenu n’est jamais du texte à lire : retirés avec leur contenu (sinon le CSS d’une
# newsletter ou le titre du document s’afficheraient en clair au début du message).
HIDDEN = frozenset({'head', 'style', 'script', 'title', 'template', 'object', 'embed', 'iframe', 'svg', 'math', 'xml',
                    'applet', 'audio', 'video', 'canvas', 'frameset', 'frame', 'select', 'textarea'})


def visible_html(source: str) -> str:
    """Corps du document HTML sans les éléments de HIDDEN ni leur contenu ; le texte qui les suit est gardé."""
    from bleach._vendor import html5lib
    from bleach._vendor.html5lib import getTreeWalker, serializer
    document = html5lib.parse(source or '', treebuilder='etree', namespaceHTMLElements=False)
    def local(tag):
        return tag.rsplit('}', 1)[-1].lower() if isinstance(tag, str) else ''
    for parent in list(document.iter()):
        previous = None
        for child in list(parent):
            if local(child.tag) in HIDDEN or not isinstance(child.tag, str):  # Commentaires et instructions aussi.
                if child.tail:
                    if previous is not None:
                        previous.tail = (previous.tail or '') + child.tail
                    else:
                        parent.text = (parent.text or '') + child.tail
                parent.remove(child)
            else:
                previous = child
    body = document.find('body')
    if body is None:
        return ''
    walker = getTreeWalker('etree')
    render = serializer.HTMLSerializer(omit_optional_tags=False, quote_attr_values='always').render
    return render(walker(body))


def safe_css(style: str) -> str:
    """Attribut style réduit aux propriétés de CSS_PROPERTIES, sans url(), ni fonction autre que les couleurs et
    calc(), ni @règle : une déclaration douteuse est retirée en entier, les autres restent."""
    import tinycss2
    kept = []
    for item in tinycss2.parse_blocks_contents(style or '', skip_comments=True, skip_whitespace=True):
        if item.type != 'declaration' or item.lower_name not in CSS_PROPERTIES:
            continue

        def safe(tokens):
            for token in tokens:
                if token.type in ('url', 'at-keyword', 'error') or token.type == 'function' and token.lower_name not in CSS_FUNCTIONS:
                    return False
                if token.type == 'ident' and token.lower_value in ('expression', 'javascript'):
                    return False
                if hasattr(token, 'arguments') and not safe(token.arguments):
                    return False
                if hasattr(token, 'content') and isinstance(token.content, list) and not safe(token.content):
                    return False
            return True
        value = tinycss2.serialize(item.value).strip()
        if not value or not safe(item.value) or re.search(r'url\s*\(|expression|javascript:|\\', value, re.I):
            continue
        kept.append(f'{item.lower_name}: {value}' + (' !important' if item.important else ''))
    return '; '.join(kept)


def clean_mail_html(source: str, attachments=(), remote_images: bool = False, keep_links: bool = False,
                    table_attributes: bool = False) -> str:
    """HTML d’un e-mail réduit à une liste blanche. Images : seulement intégrées (cid: -> data:), ou distantes en
    http(s) si l’utilisateur l’a demandé ; liens : http(s) et mailto, ou aucun. Le filtrage porte sur les balises
    analysées par bleach, jamais sur le texte produit : du texte ne peut pas se faire passer pour un attribut."""
    from bleach.css_sanitizer import CSSSanitizer
    from bleach.sanitizer import Cleaner
    from bleach._vendor.html5lib.filters.base import Filter  # html5lib embarqué par bleach.

    class Styles(CSSSanitizer):
        def sanitize_css(self, style):
            return safe_css(style)
    embedded = {a.cid: a for a in attachments if a.cid and a.content_type in IMAGE_TYPES}

    class Resources(Filter):
        def __iter__(self):
            for token in Filter.__iter__(self):
                if token.get('type') in ('StartTag', 'EmptyTag') and not (token.get('data') or {}).get((None, 'style'), 'x').strip():
                    token['data'].pop((None, 'style'), None)  # Style entièrement retiré : pas d’attribut vide.
                if token.get('type') in ('StartTag', 'EmptyTag') and token.get('name') == 'img':
                    attributes = token.setdefault('data', {})
                    source = (attributes.get((None, 'src')) or '').strip()
                    if source.lower().startswith('cid:') and source[4:] in embedded:
                        attachment = embedded[source[4:]]
                        attributes[(None, 'src')] = ('data:' + attachment.content_type + ';base64,'
                                                     + base64.b64encode(attachment.data).decode('ascii'))
                    elif not (remote_images and re.match(r'^https?://', source, re.I)):
                        continue  # Ni intégrée ni autorisée : l’image disparaît.
                elif token.get('type') == 'StartTag' and token.get('name') == 'a':
                    attributes = token.setdefault('data', {})
                    link = (attributes.get((None, 'href')) or '').strip()
                    if not (keep_links and re.match(r'^(?:https?://|mailto:)', link, re.I)):
                        attributes.pop((None, 'href'), None)
                    else:
                        attributes[(None, 'href')] = link
                yield token

    attributes = {tag: list(PRESENTATION) for tag in TAGS}
    attributes['img'] += ['src', 'alt', 'border']
    attributes['td'] += ['colspan', 'rowspan']
    attributes['th'] += ['colspan', 'rowspan']
    attributes['col'] += ['span']
    attributes['font'] += ['color', 'size', 'face']
    attributes['ol'] += ['start', 'type']
    attributes['a'] += ['href', 'title'] if keep_links else ['title']
    attributes['table'] += ['border', 'cellpadding', 'cellspacing', 'role']
    cleaner = Cleaner(tags=TAGS, attributes=attributes, protocols={'http', 'https', 'mailto', 'cid'}, strip=True,
                      strip_comments=True, filters=[Resources], css_sanitizer=Styles())
    return cleaner.clean(visible_html(source))


def safe_document(mail: Mail, remote_images: bool = False, dark: bool = False) -> str:
    """Document affiché : HTML assaini, liens http(s)/mailto conservés (le lecteur les ouvre dans le navigateur),
    CSP sans script ni ressource autre que les images autorisées. dark : texte simple sur fond sombre."""
    source = mail.html or '<pre>' + html.escape(mail.text) + '</pre>'
    safe = clean_mail_html(source, mail.attachments, remote_images=remote_images, keep_links=True)
    images = 'data: https: http:' if remote_images else 'data:'
    csp = f"default-src 'none'; img-src {images}; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    foreground, background = ('#eeeeee', '#191b1f') if dark else ('#202124', 'white')
    return ('<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'
            + html.escape(csp, quote=True) + '"><style>body{font:15px sans-serif;overflow-wrap:anywhere;padding:12px;color:#202124;background:white}'
            f'body{{color:{foreground};background:{background}}}'
            'img{max-width:100%;height:auto}pre{white-space:pre-wrap}table{max-width:100%}blockquote{border-left:3px solid #ccc;padding-left:12px}</style></head><body>'
            + safe + '</body></html>')
