
import re
import json
import html
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

from collections import Counter
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser

ARGENTINA_TZ = timezone(timedelta(hours=-3))
OUTPUT_FILE = "words.json"

SEARCHES = [
    "Tierra del Fuego política",
    "Tierra del Fuego gobierno",
    "Tierra del Fuego elecciones",
    "Ushuaia política municipal",
    "Río Grande política municipal",
    "Gustavo Melella gestión",
    "Walter Vuoto gestión",
    "Legislatura fueguina política",
    "industria fueguina empleo",
    "economía provincial Tierra del Fuego",
    "conflictos sociales Tierra del Fuego",
    "reforma constitucional Tierra del Fuego"
]

# Solo se contabilizan asuntos y protagonistas políticos.
# Se excluyen nombres de ciudades y referencias geográficas generales.

TERMS = {
    "destacado": [
        "reforma constitucional",
        "crisis industrial",
        "industria fueguina",
        "régimen de promoción industrial",
        "subsidios al gas",
        "zona fría",
        "crisis económica",
        "conflicto docente",
        "reforma laboral",
        "soberanía energética",
        "terra ignis",
        "obra pública",
        "deuda provincial",
        "salarios estatales",
        "desempleo",
        "desocupación",
        "ajuste económico",
        "emergencia económica",
        "conflicto estatal",
        "crisis habitacional"
    ],
    "conversacion": [
        "gobierno provincial",
        "gestión provincial",
        "gobierno municipal",
        "gestión municipal",
        "elecciones 2027",
        "calendario electoral",
        "concejo deliberante",
        "paritarias estatales",
        "servicios públicos",
        "energía eléctrica",
        "educación pública",
        "sistema de salud",
        "transporte público",
        "vivienda social",
        "coparticipación municipal",
        "recaudación provincial",
        "reforma política",
        "presupuesto provincial",
        "cuentas públicas",
        "política salarial"
    ],
    "otros": [
        "Gustavo Melella",
        "Melella",
        "Walter Vuoto",
        "Vuoto",
        "Jorge Lechman",
        "Gabriela Castillo",
        "Agustín Tita",
        "Federico Greve",
        "Daniel Harrington",
        "Fabiana Ríos",
        "Rosana Bertone",
        "Javier Milei",
        "Horacio Catena",
        "Oscar Martínez",
        "Matías Rodríguez",
        "Miguel Rodríguez",
        "Fuerza Patria",
        "La Libertad Avanza",
        "Unión por la Patria",
        "Somos Fueguinos"
    ],
    "contexto": [
        "Legislatura provincial",
        "Legislatura fueguina",
        "Casa de Gobierno",
        "Gobierno de Tierra del Fuego",
        "Parque Industrial",
        "puerto de Ushuaia",
        "Antártida Argentina",
        "Malvinas"
    ]
}


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def get_text(self):
        return " ".join(self.parts)


def clean_text(value):
    value = html.unescape(value or "")
    parser = TextParser()

    try:
        parser.feed(value)
        value = parser.get_text()
    except Exception:
        pass

    return re.sub(r"\s+", " ", value).strip()


def normalize(value):
    return re.sub(r"\s+", " ", value.casefold()).strip()


def count_phrase(text, phrase):
    phrase = normalize(phrase)
    pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
    return len(re.findall(pattern, text))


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
            root = ET.fromstring(fetch_feed(query))

            for item in root.findall(".//item"):
                title = clean_text(
                    item.findtext("title", default="")
                )

                description = clean_text(
                    item.findtext("description", default="")
                )

                link = item.findtext("link", default="").strip()

                if not title:
                    continue

                # Evita contar varias veces el mismo titular.
                key = normalize(title)

                if key not in articles:
                    articles[key] = {
                        "title": title,
                        "description": description,
                        "link": link
                    }

            successful_feeds += 1
            print("Consulta completada:", query)

        except Exception as error:
            print("Error en consulta:", query, error)

    print("Consultas exitosas:", successful_feeds)
    print("Publicaciones recopiladas:", len(articles))

    return list(articles.values())


def analyze_articles(articles):
    frequencies = Counter()

    for article in articles:
        title = normalize(article["title"])
        description = normalize(article["description"])

        for category, terms in TERMS.items():
            for term in terms:
                title_hits = count_phrase(title, term)
                description_hits = count_phrase(description, term)

                # Se limita la contribución de cada publicación
                # para que una repetición no infle artificialmente
                # la frecuencia de un término.
                score = min(title_hits, 1) * 4
                score += min(description_hits, 2)

                if score:
                    frequencies[(term, category)] += score

    return frequencies


def build_word_cloud(frequencies):
    selected = []

    for (term, category), count in frequencies.items():
        if count < 2:
            continue

        selected.append({
            "term": term,
            "category": category,
            "count": count
        })

    selected.sort(
        key=lambda item: (-item["count"], item["term"])
    )

    selected = selected[:24]

    if not selected:
        return []

    maximum = selected[0]["count"]
    minimum = selected[-1]["count"]

    words = []

    for item in selected:
        if maximum == minimum:
            weight = 100
        else:
            weight = int(
                15 + 85 * (
                    item["count"] - minimum
                ) / (maximum - minimum)
            )

        words.append({
            "text": item["term"].upper(),
            "weight": weight,
            "category": item["category"]
        })

    return words


def main():
    now = datetime.now(ARGENTINA_TZ)

    print("PULSO POLÍTICO")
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
            "No se encontraron suficientes menciones "
            "de los temas políticos configurados. "
            "Se conserva el archivo anterior."
        )

    result = {
        "updatedAt": now.strftime("%d/%m/%Y - %H:%M"),
        "articlesAnalyzed": len(articles),
        "words": words
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("Nube generada correctamente.")
    print("Términos encontrados:", len(words))


if __name__ == "__main__":
    main()

