"""Lecture comme Outlook : mise en forme des e-mails gardée sans danger, liens ouverts hors du lecteur."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from mailclient.core.html_security import clean_mail_html, safe_css, safe_document  # noqa: E402
from mailclient.core.parser import Mail  # noqa: E402


def test_safe_css_keeps_layout_and_drops_anything_that_loads_or_overlays():
    assert safe_css('color:red; font-size:14px; background-color:rgb(1,2,3); border:1px solid #ccc') == \
        'color: red; font-size: 14px; background-color: rgb(1,2,3); border: 1px solid #ccc'
    for style in ('background:url(http://t.example/p.gif)', 'background:#fff url(x)', 'position:fixed',
                  'z-index:99', 'width:expression(alert(1))', 'behavior:url(x.htc)', 'background-image:image-set("x" 1x)',
                  'background:var(--x)', 'background:linear-gradient(red,blue)', 'background:u\\72l(http://t.example/p)',
                  'list-style-image:url(x)'):
        assert safe_css(style) == '', style
    assert safe_css('@import url(x); color:red') == 'color: red'


def test_newsletter_keeps_its_presentation_but_not_its_tricks():
    source = ('<table width="600" bgcolor="#f3f3f3" background="http://t.example/bg.png" style="position:absolute;border:1px solid red">'
              '<tr><td align="center" style="color:#262626;font-size:28px">Titre</td></tr></table>'
              '<a href="https://partner.example" style="background:#0067b8;color:#fff;padding:12px">Se connecter</a>'
              '<a href="javascript:alert(1)" style="color:red">x</a><font color="red" face="Arial">t</font>'
              '<style>body{background:url(http://t.example/x)}</style><img src="https://t.example/p.gif">')
    html = clean_mail_html(source, keep_links=True)
    assert 'width="600"' in html and 'bgcolor="#f3f3f3"' in html and 'align="center"' in html
    assert 'style="border: 1px solid red"' in html and 'font-size: 28px' in html
    assert '<a href="https://partner.example" style="background: #0067b8; color: #fff; padding: 12px">' in html
    assert '<font color="red" face="Arial">' in html
    for forbidden in ('position', 'javascript', 'background="', 't.example', '<style', 'url('):
        assert forbidden not in html, forbidden


def test_style_script_and_title_never_show_as_text():
    html = clean_mail_html('<html><head><title>Titre</title><style>p{color:red}</style></head><body>A<style>x{}</style>B'
                           '<script>alert(1)</script>C<svg><text>s</text></svg>D</body></html>')
    assert html == 'ABCD'


def test_reader_keeps_safe_links_only():
    mail = Mail('a', 'b', 's', 'd', html='<a href="https://ok.example/x">ok</a><a href="file://srv/x">f</a>'
                                         '<a href="mailto:lea@example.com">écrire</a>')
    body = safe_document(mail).split('<body>', 1)[1]
    assert 'href="https://ok.example/x"' in body and 'href="mailto:lea@example.com"' in body and 'file:' not in body
    assert 'default-src &#x27;none&#x27;' in safe_document(mail)  # Toujours aucun script ni ressource externe.


def test_misleading_links_are_detected():
    from mailclient.tests.test_ui import APP  # noqa: F401
    from mailclient.ui.mail_view import LinkTexts, misleading
    texts = LinkTexts('<a href="https://evil.example/login">https://www.ma-banque.fr/compte</a>'
                      '<a href="https://www.ma-banque.fr/aide">Aide</a><a href="https://news.ma-banque.fr/x">ma-banque.fr</a>').texts
    assert misleading('https://evil.example/login', texts['https://evil.example/login']) == 'ma-banque.fr'
    assert misleading('https://www.ma-banque.fr/aide', texts['https://www.ma-banque.fr/aide']) == ''  # Texte ordinaire.
    assert misleading('https://news.ma-banque.fr/x', texts['https://news.ma-banque.fr/x']) == ''  # Sous-domaine du même site.


def test_formatted_mail_is_on_a_light_page_even_in_dark_theme():
    from mailclient.tests.test_ui import APP  # noqa: F401
    from mailclient.ui.mail_view import MailView
    view = MailView()
    try:
        view.set_dark(True)
        view.display(Mail('Léa <lea@example.com>', 'moi@example.com, b@example.com', 'Sujet', '', html='<p style="color:#333">Bonjour</p>'))
        assert view.paper() == 'light' and view.paper_button.isVisibleTo(view)
        assert not view.bottom_buttons['reply_all'].isHidden()  # Plusieurs destinataires : « Répondre à tous ».
        view.toggle_paper()
        assert view.paper() == 'dark'
        view.display(Mail('Léa <lea@example.com>', 'moi@example.com', 'Sujet', '', text='Texte simple'))
        assert view.paper() == 'theme' and not view.paper_button.isVisibleTo(view)
        assert view.bottom_buttons['reply_all'].isHidden()
        opened = []
        view.mailtoRequested.connect(opened.append)
        from PySide6.QtCore import QUrl
        view.open_link(QUrl('mailto:lea@example.com?subject=Salut'))
        assert opened == ['mailto:lea@example.com?subject=Salut']
    finally:
        view.shutdown()
