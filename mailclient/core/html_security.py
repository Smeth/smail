"""HTML sur liste blanche ; aucune feuille de style provenant d'un mail."""
import base64
import html
import re
from mailclient.core.parser import Mail

TAGS = {'p', 'br', 'div', 'span', 'b', 'strong', 'i', 'em', 'u', 's', 'blockquote',
        'pre', 'code', 'ul', 'ol', 'li', 'table', 'thead', 'tbody', 'tr', 'td', 'th',
        'h1', 'h2', 'h3', 'h4', 'hr', 'a', 'img'}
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


def clean_mail_html(source: str, attachments=(), remote_images: bool = False, keep_links: bool = False,
                    table_attributes: bool = False) -> str:
    """HTML d’un e-mail réduit à une liste blanche. Images : seulement intégrées (cid: -> data:), ou distantes en
    http(s) si l’utilisateur l’a demandé ; liens : http(s) et mailto, ou aucun. Le filtrage porte sur les balises
    analysées par bleach, jamais sur le texte produit : du texte ne peut pas se faire passer pour un attribut."""
    from bleach.sanitizer import Cleaner
    from bleach._vendor.html5lib.filters.base import Filter  # html5lib embarqué par bleach.
    embedded = {a.cid: a for a in attachments if a.cid and a.content_type in IMAGE_TYPES}

    class Resources(Filter):
        def __iter__(self):
            for token in Filter.__iter__(self):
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

    attributes = {'img': ['src', 'alt', 'width', 'height'], 'td': ['colspan', 'rowspan'], 'th': ['colspan', 'rowspan'],
                  'a': ['href', 'title'] if keep_links else ['title']}
    if table_attributes:
        attributes['table'] = ['border', 'cellpadding', 'cellspacing']
    cleaner = Cleaner(tags=TAGS, attributes=attributes, protocols={'http', 'https', 'mailto', 'cid'}, strip=True,
                      strip_comments=True, filters=[Resources])
    return cleaner.clean(source or '')


def safe_document(mail: Mail, remote_images: bool = False, dark: bool = False) -> str:
    source = mail.html or '<pre>' + html.escape(mail.text) + '</pre>'
    safe = clean_mail_html(source, mail.attachments, remote_images=remote_images)
    images = 'data: https: http:' if remote_images else 'data:'
    csp = f"default-src 'none'; img-src {images}; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    foreground, background = ('#eeeeee', '#191b1f') if dark else ('#202124', 'white')
    return ('<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'
            + html.escape(csp, quote=True) + '"><style>body{font:15px sans-serif;overflow-wrap:anywhere;padding:12px;color:#202124;background:white}'
            f'body{{color:{foreground};background:{background}}}'
            'img{max-width:100%;height:auto}pre{white-space:pre-wrap}table{max-width:100%}blockquote{border-left:3px solid #ccc;padding-left:12px}</style></head><body>'
            + safe + '</body></html>')
