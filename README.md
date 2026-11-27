# Edyta Studio

Wizualizacje wnętrz: wrzucasz zdjęcie pokoju, wklejasz screenshot elementu
(lampa, sofa, dywan…), piszesz „zamień lampę” i dostajesz nową wersję pokoju
z suwakiem przed/po.

```
public/index.html   – strona (wszystko w jednym pliku)
src/worker.js       – serwer: trzyma klucz API (Gemini/OpenAI), limit zapytań
wrangler.toml       – konfiguracja Cloudflare Workers
```

Klucz API jest tylko na serwerze. Strona jest otwarta (bez kodu dostępu), z limitem ok. 6 generowań na minutę z jednego adresu IP.

## Wdrożenie (jednorazowo, ok. 10 minut)

Potrzebujesz: Node.js, darmowego konta Cloudflare i klucza Gemini
(aistudio.google.com → Get API key, z podpiętymi płatnościami).

```bash
npx wrangler login                        # logowanie do Cloudflare w przeglądarce
npx wrangler secret put GEMINI_API_KEY    # wklej klucz AIza...
npx wrangler deploy                       # wypisze adres, np. https://pokoj-studio.<twoja-nazwa>.workers.dev
```

Link dla Edyty to po prostu adres z `wrangler deploy`.

## Codzienna obsługa

- **Kontrola kosztów** — budżet z alertem: console.cloud.google.com → Billing → Budgets.
- **Zmiana modelu** — `GEMINI_MODEL` w `wrangler.toml`, potem `npx wrangler deploy`.
- **Przejście na OpenAI** — `PROVIDER = "openai"` + `npx wrangler secret put OPENAI_API_KEY`.
- **Logi błędów** — panel Cloudflare → Workers → pokoj-studio → Logs.

Koszt: Cloudflare 0 zł (darmowy plan), Gemini ok. 15–20 gr za obraz.
