# AI Research Assistant

Vallabha's independently hosted instance, based on [Nitin Kumar Sharma's project](https://github.com/thenitinsharma/ai-research-assistant), used with permission. Original author credit is retained; deployment and paper-index preparation were done separately.

## Active backend

[Hugging Face Space](https://huggingface.co/spaces/vallabha1243/ai-research-backend)

The frontend uses @gradio/client and these named endpoints: /search, /ask, /match_pdf, /topics, /papers_by_topic. It handles the Gradio queue and converts table outputs into the frontend's data types.

Search displays original abstracts and cosine similarity, not generated summaries or accuracy percentages. Answers cite retrieved abstracts. PDF matching uses opening-page text and does not add uploads to the index. The collection contains 15,000 papers; it is not a comprehensive or continuously updated research database.

## Local frontend

Run npm ci, copy .env.local.example to .env.local, then npm run dev.

## Vercel

Import this GitHub repository, use the Next.js preset and repository root, and set NEXT_PUBLIC_GRADIO_SPACE=vallabha1243/ai-research-backend. Build command: npm run build. The Space ID is also the default. NEXT_PUBLIC_API_BASE_URL is no longer used.

Keep GROQ_API_KEY only in Hugging Face Space secrets. No token is needed in this public frontend. Space sleep, queue delays, GPU quotas and Groq limits can affect requests.

The deployed Gradio application and data live in the linked Space repository. The backend/ directory here is the original FastAPI implementation, retained for reference; it is not the active Gradio deployment. Do not deploy its Dockerfile expecting the current Space behavior.
