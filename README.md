# MTG Deckbuilder

Constructor de mazos de Commander/EDH usando datos en vivo de [Scryfall](https://scryfall.com).

## Estado actual

- ✅ Modelo de dominio (`CardData`, `Commander`, `Deck`)
- ✅ Soporte de comandantes únicos, **Partner** (genérico y restringido, ej. "Partner with X"), y **Choose a Background**
- ✅ Tests del modelo de dominio
- ✅ Cliente de Scryfall (`get_card_by_name`, `search`, `get_random_card`) con caché local, rate limiting e **imágenes de carta**
- ✅ Validadores de legalidad (tamaño de mazo, singleton, color identity, recuento de tierras)
- ✅ Persistencia de mazos en JSON (`decks/`)
- ✅ Importación masiva de listas de cartas (autodetección de formato)
- ✅ CLI con comandos sueltos y modo interactivo
- ✅ Simulador de probabilidades (distribución hipergeométrica), integrado en el menú interactivo
- ✅ Interfaz gráfica web (Streamlit) con imágenes de carta y vista de galería, accesible desde el móvil en red local

## Estructura

```
mtg-deckbuilder/
├── src/mtg_deckbuilder/
│   ├── __init__.py
│   ├── deck.py              # Modelo de dominio: CardData, Commander, Deck
│   ├── scryfall_client.py   # Cliente HTTP de Scryfall + caché local + imágenes
│   ├── validators.py        # Legalidad: tamaño, singleton, color identity, tierras
│   ├── storage.py           # Serialización de mazos a JSON en decks/
│   ├── deck_import.py       # Parser de listas de cartas pegadas como texto
│   ├── probability.py       # Distribución hipergeométrica de robo
│   ├── cli.py                # CLI: comandos sueltos + modo interactivo
│   └── gui/
│       ├── app.py            # Punto de entrada de Streamlit (navegación)
│       └── pages.py          # Las 4 páginas: Mis mazos, Editar, Validar, Probabilidades
├── tests/
│   ├── fixtures.py              # Cartas de prueba (sin llamar a la API)
│   ├── test_deck.py
│   ├── test_scryfall_client.py  # Tests con mocks, sin red real
│   ├── test_validators.py
│   ├── test_storage.py
│   ├── test_deck_import.py
│   ├── test_probability.py
│   └── test_cli.py
├── decks/                    # Mazos guardados (JSON)
├── pyproject.toml
├── requirements.txt
└── .gitignore
```

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate  # En Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Tests

```bash
pytest -v
```

## Diseño del modelo

`CardData` es inmutable: representa los datos crudos de una carta tal y
como vienen de Scryfall, normalizados.

`Commander` modela el slot de mando completo, que puede ser una o dos
cartas:

- Comandante único: una criatura legendaria.
- **Partner genérico**: dos cartas con la habilidad "Partner" sin restricción.
- **Partner restringido**: cartas con "Partner with X" (solo se pueden
  emparejar con esa carta específica, ej. Will // Rowan).
- **Background**: una carta con "Choose a Background" más una carta de
  tipo Background.

La identidad de color del comandante (`Commander.color_identity`) es la
unión de la identidad de color de ambas cartas cuando hay secondary,
siguiendo la regla real de Commander.

`Deck` contiene el `Commander` y el resto de cartas (`entries`), y expone
`total_cards` (que ya tiene en cuenta si el slot de comandante ocupa 1 o
2 cartas).

## Cliente de Scryfall

Importante: este cliente hace peticiones HTTP reales a `api.scryfall.com`,
así que ejecútalo en tu propia máquina (en este entorno de chat no tiene
acceso a esa red). Ejemplo de uso:

```python
from mtg_deckbuilder.scryfall_client import ScryfallClient
from mtg_deckbuilder.deck import Commander

client = ScryfallClient()
wilhelt = client.get_card_by_name("Wilhelt, the Rotcleaver")
commander = Commander(primary=wilhelt)
print(commander.display_name, commander.color_identity)

# Búsqueda con sintaxis de Scryfall
zombies = client.search("t:zombie c:bg cmc<=3")
for card in zombies:
    print(card.name, card.mana_cost)
```

Las respuestas se cachean en `.scryfall_cache/` (7 días por defecto) para
no repetir llamadas innecesarias, siguiendo la recomendación de Scryfall
de cachear localmente.

Cada `CardData` incluye `image_url` (versión "normal", 488×680px) cuando
Scryfall la tiene disponible. Para cartas de doble cara (transform,
modal DFC), se usa la imagen de la cara frontal. Nota: la imagen
completa de Scryfall ya incluye el copyright y crédito del artista, así
que mostrarla tal cual (sin recortar) cumple las condiciones de uso de
Scryfall sin pasos adicionales.

## Validadores de legalidad

`validate_deck(deck)` ejecuta cuatro chequeos y devuelve un `ValidationReport`:

- **Tamaño**: exactamente 100 cartas (comandante incluido).
- **Singleton**: máximo 1 copia por carta, salvo tierras básicas y
  excepciones conocidas (Relentless Rats, Shadowborn Apostle, etc.).
- **Color identity**: ninguna carta puede tener colores fuera de la
  identidad de color del comandante (la unión de ambos, si hay Partner).
- **Recuento de tierras**: aviso (no error) si el mazo tiene menos de 33
  o más de 42 tierras, fuera del rango habitual en EDH.

Los dos primeros y la color identity son errores (`Severity.ERROR`): si
hay alguno, `report.is_legal` es `False`. El recuento de tierras es solo
un aviso (`Severity.WARNING`) y no afecta a la legalidad.

```python
from mtg_deckbuilder.validators import validate_deck

report = validate_deck(my_deck)
print(report)              # imprime todos los problemas encontrados
print(report.is_legal)     # True si no hay errores (los avisos no cuentan)
```

## CLI

Tras instalar el paquete (`pip install -e ".[dev]"`), queda disponible el
comando `mtg-deckbuilder`. Las llamadas a Scryfall (`new`/`add`) requieren
conexión a internet; el resto funciona solo con los mazos ya guardados.

### Comandos sueltos (scripting)

```bash
mtg-deckbuilder new "Zombies" "Wilhelt, the Rotcleaver"
mtg-deckbuilder new "Friends Forever" "Thrasios, Triton Hero" --partner "Tymna the Weaver"

mtg-deckbuilder add "Zombies" "Cryptbreaker"
mtg-deckbuilder add "Zombies" "Forest" --qty 15

mtg-deckbuilder remove "Zombies" "Cryptbreaker"

mtg-deckbuilder import "Zombies" --file mi_lista.txt
cat mi_lista.txt | mtg-deckbuilder import "Zombies"

mtg-deckbuilder show "Zombies"
mtg-deckbuilder validate "Zombies"
mtg-deckbuilder list
```

El comando `import` lee, una carta por línea, desde un archivo (`--file`)
o desde stdin si se omite. Formatos admitidos en la misma lista, línea a
línea (autodetectados): `Sol Ring`, `2 Sol Ring`, `2x Sol Ring`. Las
líneas vacías o que empiezan por `//` o `#` se ignoran. Si una línea no
se encuentra en Scryfall, se informa al final sin abortar la importación
del resto.

### Modo interactivo

```bash
mtg-deckbuilder
```

Abre un menú numerado que pide los mismos datos paso a paso, útil para no
recordar la sintaxis exacta de cada comando. Ambos modos comparten la
misma lógica interna (`cli.action_*`), así que el comportamiento es
idéntico.

## Simulador de probabilidades

Calcula la probabilidad de robar cartas de interés usando la
[distribución hipergeométrica](https://es.wikipedia.org/wiki/Distribuci%C3%B3n_hipergeom%C3%A9trica)
(robo sin reemplazo). Importante: el cálculo se hace sobre el **mazo de
robo real** (99 o 98 cartas, sin contar el/los comandante(s), que viven
en el command zone y no se barajan).

Tres formas de definir el "grupo de interés":

- `probability_of_lands_by_turn`: todas las tierras del mazo.
- `probability_of_cards_by_name`: una lista de nombres concretos (ej. tus tutores).
- `probability_of_cards_by_type`: cualquier carta cuyo type_line contenga una palabra clave (ej. "Creature").

```python
from mtg_deckbuilder.probability import probability_of_lands_by_turn

result = probability_of_lands_by_turn(my_deck, target_lands=3, turn=0)
print(result.probability_at_least)   # P(al menos 3 tierras en la mano inicial)
print(result.probability_exactly)    # P(exactamente 3 tierras)
```

`turn=0` significa "solo la mano inicial de 7"; `turn=N` añade los robos
correspondientes (`on_the_play=True` no cuenta el robo del turno 1, ya
que quien empieza la partida no roba).

Disponible en el menú interactivo (opción 7: "Calcular probabilidades de
robo"), todavía no como subcomando suelto.

## Interfaz gráfica (Streamlit)

La GUI reutiliza exactamente las mismas funciones `cli.action_*` que usa
la CLI: no hay lógica de negocio duplicada, solo una capa de presentación
distinta. Cuatro páginas: Mis mazos (listar/crear, con miniatura del
comandante), Editar mazo (añadir/quitar cartas una a una, **importar una
lista completa pegada como texto**, y un resumen con **vista de galería
de imágenes** o tabla, más curva de maná), Validar, y Probabilidades (las
mismas tres modalidades del menú interactivo).

La importación de listas en la GUI usa el mismo parser que la CLI
(`deck_import.parse_card_list`): pega varias líneas en el cuadro de
texto, cada una con o sin cantidad (`Sol Ring`, `2 Sol Ring`, `2x Sol
Ring`), y la app resuelve cada una contra Scryfall. Si alguna línea no
se encuentra, se muestra el detalle sin perder las que sí se importaron
correctamente.

### Lanzar en tu propio PC

```bash
streamlit run src/mtg_deckbuilder/gui/app.py
```

Se abre automáticamente en `http://localhost:8501`.

### Acceder también desde el móvil (misma red Wi-Fi)

```bash
streamlit run src/mtg_deckbuilder/gui/app.py --server.address 0.0.0.0
```

Streamlit mostrará en la terminal una "Network URL" del tipo
`http://192.168.x.x:8501`. Abre esa misma URL desde el navegador del
móvil, estando conectado a la misma red Wi-Fi que el PC. Si no carga,
revisa que el firewall de Windows/macOS/Linux no esté bloqueando
conexiones entrantes al puerto 8501.
