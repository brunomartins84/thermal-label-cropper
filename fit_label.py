#!/usr/bin/env python3
"""
fit_label.py — encaixa um recorte na etiqueta antes de imprimir.

O -o fit-to-page do CUPS nao tem efeito nesta impressora: a cadeia de filtros
vai pro rastertodlabel do fabricante e o encaixe se perde. Sem isso o lp manda
a pagina no tamanho original e o que passa da etiqueta sai cortado.

Monta sempre uma pagina do tamanho da etiqueta, com o recorte centralizado,
girado quando isso permite uma escala maior, e com uma folga de seguranca.

A folga existe porque a area imprimivel e' menor que os 100x150mm nominais do
preset. Encostar nas bordas corta as laterais: ja' aconteceu ampliando um
recorte de 97x129mm, e de novo mandando um de 98,3mm intocado. E' a mesma folga
que o server.py (caminho do celular) usa, e la' imprime limpo.

Nunca amplia. Recorte menor que a etiqueta vai no tamanho dele, so' que
posicionado numa pagina previsivel em vez de depender de onde o filtro resolve
coloca-lo.

Uso:
    python fit_label.py entrada.pdf saida.pdf [--media LARGURAxALTURA] [--margin 0.03]
"""

import sys
import argparse
import fitz

MM = 72.0 / 25.4
SAFE_MARGIN = 0.03


def fit_page(src_doc, page_num, media_w, media_h, margin):
    """Retorna (rect de destino, angulo, escala) que maximiza a escala dentro
    da area segura, sem nunca ampliar."""
    src = src_doc[page_num].rect
    inner_w = media_w * (1 - 2 * margin)
    inner_h = media_h * (1 - 2 * margin)

    best = None
    for angle in (0, 90):
        w, h = (src.width, src.height) if angle == 0 else (src.height, src.width)
        scale = min(inner_w / w, inner_h / h, 1.0)
        if best is None or scale > best[0]:
            best = (scale, angle, w * scale, h * scale)

    scale, angle, out_w, out_h = best
    x = (media_w - out_w) / 2
    y = (media_h - out_h) / 2
    return fitz.Rect(x, y, x + out_w, y + out_h), angle, scale


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--media", default="100x150",
                   help="Tamanho da etiqueta em mm (padrao: 100x150)")
    p.add_argument("--margin", type=float, default=SAFE_MARGIN,
                   help="Folga de cada lado, em fracao da etiqueta (padrao: 0.03)")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args()

    try:
        mw, mh = (float(v) for v in args.media.lower().split("x"))
    except ValueError:
        print(f"Erro: --media invalido: {args.media}", file=sys.stderr)
        return 1

    if not 0 <= args.margin < 0.5:
        print(f"Erro: --margin fora de 0..0.5: {args.margin}", file=sys.stderr)
        return 1

    media_w, media_h = mw * MM, mh * MM

    src = fitz.open(args.src)
    out = fitz.open()
    for page_num in range(len(src)):
        rect, angle, scale = fit_page(src, page_num, media_w, media_h, args.margin)
        page = out.new_page(width=media_w, height=media_h)
        page.show_pdf_page(rect, src, page_num, rotate=angle)
        if not args.quiet:
            giro = f", girado {angle}graus" if angle else ", sem giro"
            print(f"  {scale:.0%}{giro} -> "
                  f"{rect.width / MM:.1f}x{rect.height / MM:.1f}mm "
                  f"em {mw:g}x{mh:g}mm")
    out.save(args.dst)
    out.close()
    src.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
