# Pokój Studio

Wizualizacje wnętrz: wrzucasz zdjęcie pokoju, wklejasz screenshot elementu
(lampa, sofa, dywan…), piszesz „zamień lampę” i dostajesz nową wersję pokoju
z suwakiem przed/po.

```
public/index.html   – strona (wszystko w jednym pliku)
src/worker.js       – serwer: trzyma klucz OpenAI, sprawdza kod dostępu
wrangler.toml       – konfiguracja Cloudflare Workers
```

Klucz API jest tylko na serwerze. Do przeglądarki trafia wyłącznie kod dostępu.

## Wdrożenie (jednorazowo, ok. 10 minut)

Potrzebujesz: Node.js, darmowego konta Cloudflare i klucza Gemini
(aistudio.google.com → Get API key, z podpiętymi płatnościami).

```bash
npx wrangler login                        # logowanie do Cloudflare w przeglądarce
npx wrangler secret put GEMINI_API_KEY    # wklej klucz AIza...
npx wrangler secret put ACCESS_CODES      # np. edyta-Xk29fQ7p  (kilka: po przecinku)
npx wrangler deploy                       # wypisze adres, np. https://pokoj-studio.<twoja-nazwa>.workers.dev
```

Link dla Edyty (kod wpisze się sam i zostanie zapamiętany):

```
https://pokoj-studio.<twoja-nazwa>.workers.dev/#kod=edyta-Xk29fQ7p
```

## Codzienna obsługa

- **Nowy tester** — dopisz mu kod: `npx wrangler secret put ACCESS_CODES` z listą `edyta-…,ania-…`.
- **Odcięcie dostępu** — usuń kod z listy i zapisz ponownie.
- **Kontrola kosztów** — budżet z alertem: console.cloud.google.com → Billing → Budgets.
- **Zmiana modelu** — `GEMINI_MODEL` w `wrangler.toml`, potem `npx wrangler deploy`.
- **Przejście na OpenAI** — `PROVIDER = "openai"` + `npx wrangler secret put OPENAI_API_KEY`.
- **Logi błędów** — panel Cloudflare → Workers → pokoj-studio → Logs.

Koszt: Cloudflare 0 zł (darmowy plan), Gemini ok. 15–20 gr za obraz.
