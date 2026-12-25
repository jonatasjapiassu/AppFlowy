"""Lê o documento e devolve (texto, avisos). O programa não grava nada em disco."""
import io
import os
import re
import shutil
import subprocess
import zipfile
from html.parser import HTMLParser
from pathlib import PurePath

from defusedxml.ElementTree import fromstring

LIMITE = 60 * 1024 * 1024
LIMITE_ABERTO = 400 * 1024 * 1024


class LeituraError(Exception):
    pass


def _zip(dados):
    try:
        z = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile as e:
        raise LeituraError("O arquivo está corrompido ou protegido por senha.") from e
    if sum(i.file_size for i in z.infolist()) > LIMITE_ABERTO:
        raise LeituraError("O arquivo é grande demais depois de aberto.")
    return z


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _docx(dados):
    z, avisos, partes = _zip(dados), [], []
    ordem = ["word/document.xml"] + sorted(n for n in z.namelist() if re.fullmatch(
        r"word/(?:header|footer)\d*\.xml|word/(?:footnotes|endnotes|comments)\.xml", n))
    titulos = {"header": "CABEÇALHO", "footer": "RODAPÉ", "footnotes": "NOTAS DE RODAPÉ", "endnotes": "NOTAS FINAIS", "comments": "COMENTÁRIOS"}
    vistos = set()
    for nome in ordem:
        if nome not in z.namelist():
            continue
        raiz = fromstring(z.read(nome))
        if any(_local(e.tag) == "del" for e in raiz.iter()):
            avisos.append("Há texto excluído com controle de alterações. Ele ficou fora do resultado.")
        texto = _paragrafos(raiz).strip()
        if not texto or texto in vistos:
            continue
        vistos.add(texto)
        tipo = re.match(r"word/([a-z]+)", nome)[1]
        partes.append(f"\n[{titulos[tipo]}]\n{texto}" if tipo in titulos else texto)
    if any(n.startswith("word/media/") for n in z.namelist()):
        avisos.append("O documento tem imagens. O conteúdo delas não foi lido nem vai para o resultado.")
    return "\n".join(partes), avisos


def _paragrafos(raiz):
    """Junta os pedaços de cada parágrafo, para que um nome partido em dois formatos seja lido inteiro."""
    saida = []

    def anda(e):
        t = _local(e.tag)
        if t in ("del", "instrText", "Fallback", "delText"):
            return
        if t == "t":
            saida.append(e.text or "")
        elif t == "tab":
            saida.append("\t")
        elif t in ("br", "cr"):
            saida.append("\n")
        elif t == "noBreakHyphen":
            saida.append("-")
        for f in e:
            anda(f)
        if t == "p":
            saida.append("\n")
        elif t == "tc":
            while saida and saida[-1] == "\n":
                saida.pop()
            saida.append(" | ")
        elif t == "tr":
            saida.append("\n")

    anda(raiz)
    return re.sub(r"\n{3,}", "\n\n", "".join(saida))


def _odf(dados):
    raiz, saida, avisos = fromstring(_zip(dados).read("content.xml")), [], []

    def anda(e):
        t = _local(e.tag)
        if t == "tracked-changes":
            avisos.append("Há texto excluído com controle de alterações. Ele ficou fora do resultado.")
            return
        saida.append(e.text or "")
        if t == "s":
            saida.append(" " * int(next((v for k, v in e.attrib.items() if _local(k) == "c"), 1)))
        elif t == "tab":
            saida.append("\t")
        elif t == "line-break":
            saida.append("\n")
        for f in e:
            anda(f)
            saida.append(f.tail or "")
        if t in ("p", "h"):
            saida.append("\n")
        elif t == "table-cell":
            while saida and saida[-1] in ("\n", ""):
                saida.pop()
            saida.append(" | ")
        elif t == "table-row":
            saida.append("\n")

    corpo = next((e for e in raiz.iter() if _local(e.tag) == "body"), raiz)
    anda(corpo)
    return re.sub(r"(?: \| )+\n", "\n", "".join(saida)), avisos


def _pptx(dados):
    z = _zip(dados)
    nomes = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/(?:slides|notesSlides)/\w+\.xml", n)),
                   key=lambda n: (int(re.search(r"(\d+)\.xml", n)[1]), n))
    return "\n\n".join(_paragrafos(fromstring(z.read(n))).strip() for n in nomes), []


def _xlsx(dados):
    import openpyxl

    _zip(dados)
    livro, saida, avisos = openpyxl.load_workbook(io.BytesIO(dados), data_only=True), [], []
    for aba in livro.worksheets:
        if aba.sheet_state != "visible":
            avisos.append("A planilha tem aba oculta, que também foi lida.")
        saida.append(f"\n[ABA {aba.title}]")
        for linha in aba.iter_rows():
            celulas = [_celula(c.value) for c in linha]
            if any(celulas):
                saida.append(" | ".join(celulas))
            for c in linha:
                if c.comment:
                    saida.append(f"Comentário em {c.coordinate}: {c.comment.text}")
    return "\n".join(saida), avisos


def _celula(v):
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m/%Y %H:%M").removesuffix(" 00:00") if hasattr(v, "year") else v.strftime("%H:%M")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _xls(dados):
    import xlrd

    livro, saida = xlrd.open_workbook(file_contents=dados), []
    for aba in livro.sheets():
        saida.append(f"\n[ABA {aba.name}]")
        for l in range(aba.nrows):
            valores = [xlrd.xldate_as_datetime(c.value, livro.datemode) if c.ctype == xlrd.XL_CELL_DATE else c.value for c in aba.row(l)]
            saida.append(" | ".join(_celula(v) for v in valores))
    return "\n".join(saida), []


class _HTML(HTMLParser):
    BLOCO = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.saida, self.mudo = [], 0

    def handle_starttag(self, tag, attrs):
        self.mudo += tag in ("script", "style", "template")
        if tag in self.BLOCO:
            self.saida.append("\n")
        elif tag in ("td", "th"):
            self.saida.append(" | ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template"):
            self.mudo = max(0, self.mudo - 1)
        elif tag in self.BLOCO:
            self.saida.append("\n")

    def handle_data(self, d):
        if not self.mudo:
            self.saida.append(re.sub(r"\s+", " ", d))


def _html(dados):
    p = _HTML()
    p.feed(_texto(dados)[0])
    return re.sub(r" *\n\s*\n+", "\n\n", "".join(p.saida)), []


def _texto(dados):
    for cod in ("utf-8-sig", "cp1252"):
        try:
            return dados.decode(cod), []
        except UnicodeDecodeError:
            continue
    return dados.decode("latin-1"), []


def _rtf(dados):
    from striprtf.striprtf import rtf_to_text

    return rtf_to_text(_texto(dados)[0], errors="ignore"), []


def _tesseract():
    # O instalador do Windows não coloca o programa no caminho de busca.
    padrao = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    return shutil.which("tesseract") or (padrao if os.path.exists(padrao) else "")


def tem_ocr():
    if not _tesseract():
        return False
    r = subprocess.run([_tesseract(), "--list-langs"], capture_output=True, text=True, timeout=20)
    return "por" in r.stdout.split()


def _ocr(png):
    r = subprocess.run([_tesseract(), "stdin", "stdout", "-l", "por"], input=png, capture_output=True, timeout=180)
    if r.returncode:
        raise LeituraError("O reconhecimento da imagem falhou.")
    return r.stdout.decode("utf-8", "replace")


def _pdf(dados):
    import pypdfium2 as pdfium

    try:
        doc = pdfium.PdfDocument(dados)
    except pdfium.PdfiumError as e:
        raise LeituraError("O PDF está corrompido ou protegido por senha.") from e
    ocr, paginas, sem_texto, lidas = tem_ocr(), [], [], []
    for n, pagina in enumerate(doc, 1):
        texto = pagina.get_textpage().get_text_bounded().replace("\r\n", "\n").replace("\ufffe", "")
        # Página escaneada costuma trazer só o carimbo da assinatura em texto; o resto é imagem.
        imagem = any(o.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE for o in pagina.get_objects())
        if len(texto.strip()) < 200 and imagem:
            if ocr:
                buf = io.BytesIO()
                pagina.render(scale=300 / 72).to_pil().save(buf, "PNG")
                texto += "\n" + _ocr(buf.getvalue())
                lidas.append(n)
            else:
                sem_texto.append(n)
        paginas.append(texto)
    avisos = []
    if lidas:
        avisos.append(f"Páginas lidas de imagem, confira a leitura: {_faixa(lidas)}.")
    if sem_texto:
        avisos.append(f"Páginas escaneadas que NÃO foram lidas: {_faixa(sem_texto)}. Instale o Tesseract com o idioma português para lê-las.")
    # Desfaz a quebra de linha no meio da frase, que partiria nomes e endereços.
    return re.sub(r"(?<=[a-zà-ú,;])\n(?=[a-zà-úA-ZÀ-Ú0-9])", " ", "\n\n".join(paginas)), avisos


def _faixa(ns):
    return ", ".join(map(str, ns[:30])) + (" e outras" if len(ns) > 30 else "")


def _imagem(dados):
    if not tem_ocr():
        raise LeituraError("Para ler imagem, instale o Tesseract com o idioma português.")
    return _ocr(dados), ["Texto lido de imagem: confira a leitura."]


LEITORES = {
    ".docx": _docx, ".docm": _docx, ".odt": _odf, ".ods": _odf, ".odp": _odf, ".pptx": _pptx, ".xlsx": _xlsx, ".xlsm": _xlsx,
    ".xls": _xls, ".html": _html, ".htm": _html, ".rtf": _rtf, ".pdf": _pdf, ".txt": _texto, ".md": _texto, ".csv": _texto,
    ".png": _imagem, ".jpg": _imagem, ".jpeg": _imagem, ".tif": _imagem, ".tiff": _imagem,
}


def ler(nome, dados):
    ext = PurePath(nome).suffix.lower()
    if len(dados) > LIMITE:
        raise LeituraError("O arquivo passa de 60 MB. Divida-o em partes.")
    if ext == ".doc":
        raise LeituraError("Formato .doc antigo: abra no Word ou no LibreOffice e salve como .docx.")
    if ext not in LEITORES:
        raise LeituraError(f"Formato não aceito. Use: {', '.join(sorted(LEITORES))}.")
    try:
        texto, avisos = LEITORES[ext](dados)
    except LeituraError:
        raise
    except Exception as e:
        raise LeituraError("Não foi possível ler o arquivo. Ele pode estar corrompido ou protegido por senha.") from e
    texto = texto.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ").replace("\u200b", "").replace("\u00ad", "").replace("\x00", "")
    if not texto.strip():
        raise LeituraError("Não há texto legível no arquivo." + (" " + " ".join(avisos) if avisos else ""))
    return texto.strip(), list(dict.fromkeys(avisos))
