# React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and [`typescript-eslint`](https://typescript-eslint.io) in your project.

## Azure AI Speech voices

The backend fetches the regional Azure voice catalog from Microsoft's
`/cognitiveservices/voices/list` endpoint and returns only provider-declared
voice names, locales, and genders to the frontend. The list and synthesis
therefore update for each selected target language and Azure resource region.
Pallavi (`ta-IN-PallaviNeural`) and Valluvar (`ta-IN-ValluvarNeural`) are
available when Azure returns them for the configured region.
See Microsoft's [REST voice-list API](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-text-to-speech#get-a-list-of-voices)
and [language and voice support](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts).

Copy `.env.example` to `.env` and set both values from the same Azure Speech
resource:

```env
AZURE_SPEECH_KEY=your-resource-key
AZURE_SPEECH_REGION=your-resource-region
```

Do not commit `.env` or put these values in frontend code. For example, on
Windows PowerShell, run `Copy-Item .env.example .env`, then edit `.env`.

Install dependencies and run the backend and Vite in separate terminals:

```sh
npm install
npm run server
npm run dev
```

Vite proxies `/api/speech` and `/api/health` to the local API on port 3001.
Check `http://127.0.0.1:3001/api/health` to confirm the backend is listening
and whether the required environment variables are present. The endpoint does
not return credentials. Azure failures include sanitized service diagnostics.
In production, route both paths to the Node API with your hosting platform's
reverse proxy and configure the Azure values as server-side secrets.

Run backend tests with `npm run test:server`. The English/Azure voice IDs are
not hardcoded: they come from Microsoft's live region-specific catalog.
