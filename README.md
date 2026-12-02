# Keukenhof

**Курстық жұмыстың тақырыбы** — «Гүлдерге онлайн тапсырыс беру веб-сайты»

**Орындаған** — Алиханова Дилроза Алимжановна

Keukenhof — қазақ тіліндегі гүл дүкенінің оқу жобасы. Атауы Нидерландтағы [Keukenhof гүл саябағынан](https://www.keukenhof.nl/en/about-us) алынған. Каталогтағы бағалар, тапсырыстар және жеткізу шарттары демонстрацияға арналған.

## Windows жүйесінде іске қосу

1. Python 3.10 немесе одан жаңа нұсқасы орнатылғанын тексеріңіз.
2. Жоба бумасындағы `start-keukenhof.cmd` файлын ашыңыз. Бірінші рет ашқанда тәуелділіктер интернет арқылы орнатылады.
3. Браузерде дүкен автоматты түрде ашылады. Әдеттегі мекенжай — `http://127.0.0.1:8115`. Егер порт бос болмаса, іске қосу терезесінде жаңа мекенжай көрсетіледі.

Серверді тоқтату үшін іске қосу терезесінде `Ctrl+C` пернелерін басыңыз. Windows растау сұраса, `Y` пернесін басыңыз. Алғаш іске қосқанда `demo/keukenhof.sqlite3` бастапқы дерекқоры `data/keukenhof.sqlite3` мекенжайына көшіріледі. Тіркелгілер, тапсырыстар және каталогтағы өзгерістер жұмыс дерекқорында сақталады.

## macOS жүйесінде іске қосу

1. Python 3.10 немесе одан жаңа нұсқасын орнатыңыз.
2. Finder арқылы жоба бумасындағы `start-keukenhof.command` файлын екі рет шертіңіз. Алғаш іске қосқанда тәуелділіктер интернет арқылы орнатылады.
3. Сайт браузерде автоматты түрде ашылады. Серверді тоқтату үшін Terminal терезесінде `Control+C` басыңыз.

Егер Finder іске қосуға рұқсат бермесе, Terminal арқылы жоба бумасына өтіп, `chmod +x start-keukenhof.command` пәрменін бір рет орындаңыз.

## Демо тіркелгілер

«Кіру» бетінде рөлді таңдап, бірден кіре аласыз. Қолмен кіру үшін төмендегі электрондық пошта мекенжайын және `KeukenhofDemo26!` демо құпиясөзін пайдаланыңыз.

| Рөл | Электрондық пошта |
| --- | --- |
| Сатып алушы | `buyer@keukenhof.test` |
| Сатушы | `seller@keukenhof.test` |
| Әкімші | `admin@keukenhof.test` |

## Демонстрация

1. «Гүл шоғын құрастыру» бетін ашыңыз. «49 сабақ» түймесі қызыл раушанның санын 49-ға қояды. Бір гүл шоғына әртүрлі гүлден 3–101 сабақ қосуға болады. Маусым бойынша сүзіп, орам түрін таңдаңыз. Баға бірден жаңарады.
2. Жеке немесе дайын гүл шоғын себетке салыңыз. Себеттегі «Құрамын өзгерту» сілтемесі арқылы жеке гүл шоғының құрамы мен орамын өңдеңіз. «Тапсырысты рәсімдеу» батырмасын басып, кіру бетінде «Сатып алушы ретінде кіру» түймесін таңдаңыз.
3. Алушының деректерін, жеткізу күнін және қажет болса ашықхат мәтінін енгізіңіз. Расталған тапсырыс «Тапсырыстарым» бөлімінде көрінеді. Сатып алушы «Жаңа» күйіндегі тапсырыстан бас тарта алады.
4. Тіркелгіден шығып, «Сатушы ретінде кіру» түймесін таңдаңыз. Сатушы гүл қосады, оның маусымын, сабақ бағасын және қорын белгілейді. «Тапсырыстардағы гүлдер» бөлімінде сатушы өз гүлдері қолданылған тапсырыстарды көреді.
5. «Әкімші ретінде кіру» түймесін таңдаңыз. Басқару панелінен тапсырыстың күйін және дайын гүл шоқтарының каталогын өңдеңіз. Негізгі мәзірдегі «API» сілтемесі Swagger UI бетін ашады. API мен оның құжаттамасы әкімші тіркелгісіне ғана қолжетімді.

## Технологиялар

FastAPI, Uvicorn, Pydantic, SQLAlchemy, SQLite, Jinja2, HTML, CSS және JavaScript. Тапсырыс сомасы мен қолда бар қор серверде тексеріледі. Рәсімделген тапсырыста әр гүл шоғының құрамы, саны және сол кездегі бағасы сақталады. Тапсырыстан бас тартылғанда гүл қоры қайта есептеледі.

Басты беттегі композиция, каталогтағы гүл шоқтары және құрастыру бөліміндегі жеке гүлдердің фотосуреттері ImageGen арқылы жасалды. Кескіндер `static/images/` бумасында сақталған. Оқу жобасында төлем алынбайды.

<details>
<summary>Кескін жасауға арналған ImageGen сұраулары</summary>

**Басты бет (`static/images/hero.webp`)**

> Photorealistic editorial hero photograph for an independent Kazakhstan flower boutique. Landscape 3:2. A generous natural Dutch-garden hand-tied bouquet of raspberry pink and pale blush ranunculus, deep burgundy and peach tulips, sprigs of airy white flowers and elongated leafy stems loosely wrapped in warm ivory florist paper. Bouquet lies at a dynamic gentle diagonal from lower right to upper left on a matte warm rose-brown table or wall, with a soft afternoon window shadow and visible faint plaster texture. Blooms large and tactile with distinct petals, no plastic, no decor or props. Flower heads in central 70% for portrait-ish responsive crops. Dark romantic but softly lit, refined analog still life, realistic not overprocessed, palette rosewood pink and wine, delicate contrast. Full-bleed photograph, no text, no watermark, no border.

**Каталог (`static/images/` бумасындағы тоғыз WebP файлы)**

> A production raster contact sheet of exactly nine separate photorealistic flower boutique product photographs in a seamless 3 columns by 3 rows equal grid. Square image. NO margins, NO gutters, NO lines, no words or symbols. Each of the nine equal square tiles has its own uniform solid studio wall and a DIFFERENT single complete hand-tied bouquet with real flowers and florist paper, front three-quarter studio product view, bouquet centered with generous roughly 13% padding on all sides so it will never touch or cross tile boundaries, soft window shadows, no vases, modern Kazakhstan boutique, no people. Row 1 from left: vivid raspberry pink tulips wrapped in pale pink on pale blush wall; ivory white roses with eucalyptus wrapped in off-white on warm stone wall; deep wine red roses wrapped in muted dusty plum on terracotta-rose wall. Row 2: pink peonies with a few white ranunculus wrapped in white on lilac-pink wall; yellow tulips wrapped in warm white on pale butter wall; pastel pink lisianthus and cream garden roses wrapped in oatmeal on light blush wall. Row 3: purple tulips wrapped in paper on lilac wall; bright peach spray roses wrapped in peach on warm apricot wall; mixed burgundy ranunculus, coral tulips and small white blossoms wrapped in paper on dusty mauve wall. Match the quality of high-end florist e-commerce editorial photography. No typography. No overlap or collage elements outside the nine even rectangular studio photographs.

**Құрастыру бөлімі (`static/images/stem-*.webp`)**

> Create one square production contact sheet containing nine separate photorealistic flower stem product photos in an EXACT 3 column by 3 row grid, equal tiles, with no gaps, no gutters, no borders. Each tile is an individual image of a SINGLE flower stem freshly cut, with a clean diagonal from bloom above left of center to stem end below right, front three-quarter studio view, flower clearly recognizable and quite large yet enough breathing room so all parts fit comfortably within its own tile. A hint of window light and textured soft pale plaster throughout, modern high-end floristry, no vase, no wrapping, no human hands. Exact sequence: top left deep red garden rose on pale muted blush; top middle ivory white garden rose on antique warm pink; top right pink rose on pastel mauve. Middle left a purple tulip on pale lilac; middle middle a many-petalled blush pink peony with soft green foliage on pale beige; middle right a vibrant yellow sunflower on wheat cream. Bottom left a wine-burgundy disbud chrysanthemum with many slim petals on pale muted terracotta; bottom middle a white trumpet amaryllis with two visible flowers on smoky dusty soft pink; bottom right white lisianthus with bud on muted pale sage. Keep each distinct flower centered within its tile and ensure no elements cross tile boundaries. Smooth photography with natural real botanical texture. No text, letters, names, numbering, watermark.

</details>
