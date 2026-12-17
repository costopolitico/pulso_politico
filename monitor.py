
import re
import json
import html
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

from collections import Counter
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser


# ==========================================
# PULSO POLITICO - COSTO POLITICO
# Monitoreo de agenda politica fueguina
# ==========================================

ARGENTINA_TZ = timezone(timedelta(hours=-3))

OUTPUT_FILE = "words.json"

SEARCHES = [
    "Tierra del Fuego política",
    "Tierra del Fuego gobierno",
    "Tierra del Fuego elecciones",
    "Ushuaia política",
    "Río Grande política",
    "Melella Tierra del Fuego",
    "Vuoto Ushuaia",
    "Legislatura Tierra del Fuego",
    "industria fueguina política",
    "municipios Tierra del Fuego"
]

STOPWORDS = set("""
a al algo algunas algunos ante antes como con contra cual cuando
de del desde donde durante e el ella ellas ellos en entre era
es esa esas ese eso esos esta estaba están estas este esto estos
fue ha hacia hasta hay la las le les lo los más me mi mis
mientras muy ni no nos o otra otras otro otros para pero por
porque que quien se sea según sin sobre son su sus también te
tiene tienen todo todos tras tu tus un una unas uno unos y ya
""".split())

# Expresiones politicas y nombres propios relevantes.
# Se cuentan cuando aparecen en las publicaciones.

PHRASES = [
    "Gustavo Melella",
    "Walter Vuoto",
    "Jorge Lechman",
    "Gabriela Castillo",
    "Agustín Tita",
    "Federico Greve",
    "Daniel Harrington",
    "Fabiana Ríos",
    "Rosana Bertone",
    "Javier Milei",
    "Río Grande",
    "Tierra del Fuego",
    "Ushuaia",
    "Tolhuin",
    "Legislatura provincial",
    "reforma constitucional",
    "industria fueguina",
    "obra pública",
    "crisis económica",
    "empleo público",
    "energía eléctrica",
    "régimen industrial",
    "gobierno provincial",
    "concejo deliberante"
]


class HTMLTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def get_text(self):
        return " ".join(self.parts)


def clean_text(value):
    value = html.unescape(value or "")
    parser = HTMLTextParser()

    try:
        parser.feed(value)
        value = parser.get_text()
    except Exception:
        pass

    return re.sub(r"\s+", " ", value).strip()


def normalize(value):
    return value.casefold()


def fetch_feed(query):
    encoded = urllib.parse.quote(query)

    url = (
        "https://news.google.com/rss/search?q="
        + encoded
        + "&hl=es-419&gl=AR&ceid=AR:es-419"
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; PulsoPolitico/1.0)"
        }
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()


def collect_articles():
    articles = {}
    successful_feeds = 0

    for query in SEARCHES:
        try:
            content = fetch_feed(query)
            root = ET.fromstring(content)

            items = root.findall(".//item")

            for item in items:
                title = clean_text(
                    item.findtext("title", default="")
                )

                description = clean_text(
                    item.findtext("description", default="")
                )

                link = item.findtext("link", default="").strip()

                if not title:
                    continue

                # Evita duplicar publicaciones encontradas
                # mediante diferentes búsquedas.
                key = link or normalize(title)

                articles[key] = {
                    "title": title,
                    "description": description
                }

            successful_feeds += 1

            print("Consulta completada:", query)

        except Exception as error:
            print("No se pudo consultar:", query, error)

    print("Consultas exitosas:", successful_feeds)
    print("Publicaciones recopiladas:", len(articles))

    return list(articles.values())


def analyze_articles(articles):
    frequencies = Counter()

    for article in articles:
        title = article["title"]
        description = article["description"]

        # Los títulos tienen mayor peso que las descripciones.
        title_text = normalize(title)
        description_text = normalize(description)

        for phrase in PHRASES:
            phrase_normalized = normalize(phrase)

            if phrase_normalized in title_text:
                frequencies[phrase.upper()] += 3

            if phrase_normalized in description_text:
                frequencies[phrase.upper()] += 1

        # Análisis de palabras individuales.
        title_words = re.findall(
            r"[a-záéíóúüñ]{4,}",
            title_text
        )

        description_words = re.findall(
            r"[a-záéíóúüñ]{4,}",
            description_text
        )

        for word in title_words:
            if word not in STOPWORDS:
                frequencies[word.upper()] += 3

        for word in description_words:
            if word not in STOPWORDS:
                frequencies[word.upper()] += 1

    return frequencies


def build_word_cloud(frequencies):
    # Se excluyen términos demasiado genéricos.
    excluded = {
        "ARGENTINA",
        "NACIONAL",
        "PROVINCIAL",
        "PROVINCIALES",
        "INFORMACIÓN",
        "NOTICIAS",
        "POLÍTICA",
        "POLITICA",
        "GOBIERNO",
        "GOBIERNOS"
    }

    filtered = [
        (word, count)
        for word, count in frequencies.items()
        if word not in excluded and count >= 2
    ]

    filtered.sort(
        key=lambda item: (-item[1], item[0])
    )

    # Máximo de 24 términos.
    selected = filtered[:24]

    if not selected:
        return []

    maximum = selected[0][1]
    minimum = selected[-1][1]

    words = []

    for index, (word, count) in enumerate(selected):

        if maximum == minimum:
            weight = 100
        else:
            weight = int(
                15 + 85 * (count - minimum) / (maximum - minimum)
            )

        if index < 3:
            category = "destacado"
        elif index < 8:
            category = "conversacion"
        elif index < 16:
            category = "otros"
        else:
            category = "contexto"

        words.append({
            "text": word,
            "weight": weight,
            "category": category
        })

    return words


def main():
    now = datetime.now(ARGENTINA_TZ)

    print("Iniciando monitoreo de agenda politica...")
    print("Fecha:", now.strftime("%d/%m/%Y %H:%M"))

    articles = collect_articles()

    if not articles:
        raise RuntimeError(
            "No se encontraron publicaciones. "
            "Se conserva el archivo anterior."
        )

    frequencies = analyze_articles(articles)
    words = build_word_cloud(frequencies)

    if not words:
        raise RuntimeError(
            "No se obtuvieron suficientes menciones. "
            "Se conserva el archivo anterior."
        )

    result = {
        "updatedAt": now.strftime("%d/%m/%Y - %H:%M"),
        "articlesAnalyzed": len(articles),
        "words": words
    }

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("Nube de palabras generada correctamente.")
    print("Terminos publicados:", len(words))


if __name__ == "__main__":
    main()
