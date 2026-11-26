"""Logo et icône de Sirro Mail : carré bleu, enveloppe (pictogramme Lucide « mail ») et pastille « SM ».

  python tools/make_icon.py          mailclient/ui/assets/smail.ico (16 à 256 px) et smail.png (256 px),
                                     dessinés depuis mailclient/ui/assets/sirro-mail.svg
  python tools/make_icon.py --svg    régénère sirro-mail.svg (à lancer sous Windows, polices disponibles)

Le SVG ne dépend d’aucune police : les lettres SM y sont des tracés. L’icône se construit donc à l’identique
dans la CI (QT_QPA_PLATFORM=offscreen, sans polices système) et le paquet MSIX en reprend les logos.
"""
import struct
import sys
from pathlib import Path
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QGuiApplication, QImage, QPainter, QPainterPath
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'mailclient' / 'ui' / 'assets'
LOGO = ASSETS / 'sirro-mail.svg'
SIZES = (16, 24, 32, 48, 64, 128, 256)
BLUE = '#275BCC'  # Accent « Bleu » par défaut du thème clair.


def render(size: int) -> bytes:
    """PNG carré du logo à cette taille."""
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(LOGO.read_bytes())).render(painter, QRectF(0, 0, size, size))
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, 'PNG')
    return bytes(data)


def build_ico(images: list[tuple[int, bytes]]) -> bytes:
    """ICO à entrées PNG (pris en charge depuis Windows Vista)."""
    header = struct.pack('<HHH', 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, payload = b'', b''
    for size, png in images:
        dimension = 0 if size >= 256 else size
        entries += struct.pack('<BBBBHHII', dimension, dimension, 0, 0, 1, 32, len(png), offset + len(payload))
        payload += png
    return header + entries + payload


def path_data(path: QPainterPath) -> str:
    out, i = [], 0
    while i < path.elementCount():
        element = path.elementAt(i)
        if element.isMoveTo():
            out.append(f'M{element.x:.2f} {element.y:.2f}')
            i += 1
        elif element.isLineTo():
            out.append(f'L{element.x:.2f} {element.y:.2f}')
            i += 1
        else:  # Courbe de Bézier cubique : point de contrôle, puis deux éléments de données.
            control, end = path.elementAt(i + 1), path.elementAt(i + 2)
            out.append(f'C{element.x:.2f} {element.y:.2f} {control.x:.2f} {control.y:.2f} {end.x:.2f} {end.y:.2f}')
            i += 3
    return ' '.join(out) + ' Z'


def write_svg() -> None:
    """Logo de référence (512 px) : la police Segoe UI sert une seule fois, pour convertir SM en tracés."""
    size = 512
    margin = size * 0.17
    envelope = QRectF(margin * 0.9, margin * 0.9, size - 2.3 * margin, size - 2.3 * margin)
    center, radius = QPointF(size * 0.72, size * 0.72), size * 0.2
    font = QFont('Segoe UI')
    font.setPixelSize(int(radius * 0.95))
    font.setWeight(QFont.Black)
    font.setLetterSpacing(QFont.PercentageSpacing, 96)
    text = QPainterPath()
    text.addText(0, 0, font, 'SM')
    box = text.boundingRect()
    if box.width() < radius * 0.5:
        raise SystemExit('Police Segoe UI indisponible : lancez --svg sous Windows, sans QT_QPA_PLATFORM=offscreen.')
    text.translate(center.x() - box.center().x(), center.y() - box.center().y())
    LOGO.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">
  <!-- Logo Sirro Mail : carré bleu, enveloppe (pictogramme Lucide « mail », licence ISC), pastille « SM ».
       Généré par tools/make_icon.py (option svg) ; les lettres sont des tracés (aucune police nécessaire). -->
  <rect width="{size}" height="{size}" rx="{size * 0.22:.2f}" fill="{BLUE}"/>
  <g transform="translate({envelope.x():.2f} {envelope.y():.2f}) scale({envelope.width() / 24:.4f})" fill="none" stroke="#FFFFFF"
     stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <path d="m22 7-8.991 5.727a2 2 0 0 1-2.009 0L2 7"/>
    <rect x="2" y="4" width="20" height="16" rx="2"/>
  </g>
  <circle cx="{center.x():.2f}" cy="{center.y():.2f}" r="{radius:.2f}" fill="#FFFFFF" stroke="{BLUE}" stroke-width="{size * 0.035:.2f}"/>
  <path fill="{BLUE}" d="{path_data(text)}"/>
</svg>
''', encoding='utf-8')


def main():
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    if '--svg' in sys.argv:
        write_svg()
        print('Logo écrit dans', LOGO)
    images = [(size, render(size)) for size in SIZES]
    (ASSETS / 'smail.ico').write_bytes(build_ico(images))
    (ASSETS / 'smail.png').write_bytes(images[-1][1])
    del app
    print('Icône écrite dans', ASSETS)


if __name__ == '__main__':
    main()
