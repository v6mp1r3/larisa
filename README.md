# Larisa

**A local banking assistant for Moldova, by chat and voice.**

Larisa answers banking questions in Romanian, Russian, or a mix of both. It is designed to run on the bank's own hardware. When it is not sure, it hands the conversation to a human operator with a summary.

Built for the XMAS FAF Hackathon 2026, Sigmoid challenge [Sovereign AI on a budget](docs/XMAS_FAF_Hackathon_2026_Sigmoid_Challenge.md).

## Contents

- [Project status](#project-status)
- [Getting started](#getting-started)
- [The problem](#the-problem)
- [The solution](#the-solution)
- [Users and hypotheses](#users-and-hypotheses)
- [Business and market](#business-and-market)
- [Application design](#application-design)
- [Sources](#sources)

## Project status

This README describes the full product concept. What exists today is a working prototype:

- **Speech and decision models:** trained and running offline on one Mac. Two Whisper models write the message down together, a word list cleans the spelling, and our own decision model picks one of 8 departments or a person. It learned from a larger open model that ran offline on the same Mac, see [how it was trained](router/teach/README.md).
- **Backend:** sessions, text and voice endpoints, escalation and operator takeover. It starts in practice mode with stubs. Live mode (`DEMO_STUB_MODE=0`) uses our trained speech, cleanup and routing models, see the [backend guide](backend/README.md).
- **Frontend:** a demo bank page with the Larisa widget, connected to the backend.
- **Operator page:** a login and a live queue at `/operator`, where an operator can take over a case.
- **Not built yet:** document search (RAG) and the generated answers described below. Larisa's replies are fixed texts for each department.
- **Example values:** product offers and exchange rates belong to a fictional bank and are labelled as demo values. In live mode, scores, times and counts come from the models and the backend.

### Current results

Speed, memory and the exact-text result were measured on 20 December 2026 on a MacBook Air (M1, 8 GB), with the app's network access blocked. The speech and real-message results were measured offline on a MacBook with M1 Pro (32 GB). Details: [results](docs/results.md) and [benchmark](benchmark/README.md).

| | Result | Tested on |
| --- | --- | --- |
| Words wrong, mixed speech | **14.8%** (best open model before training: 42.8%) | 136 read recordings, new voice and phrases |
| Right department, exact text | **94%** (first version: 83%) | 115 phrases |
| Right department, from speech | **93%** (first version: 80.5%), 15 of 16 fraud cases caught | 115 recordings, new voice and phrases |
| Right department, real typed messages | **31 of 40** (first version: 29), 8 of 8 fraud cases | 40 messages written by people |
| Time per voice message | **25 to 31 s** for 3 to 6 s of speech, 41 to 43 s for 27 s | synthetic-voice recordings, 8 GB Mac |

**Compared with large models:** on our mixed phrases, our small model gets 94% and the largest models 97 to 100%. On the 40 real messages they are still clearly better: Inkling 2 Small got 40 right, Nemotron 3.5 Super 120B 38 and three Claude models 37 to 40, against 30 for ours in the same test. Qwen3.6-27B, the open model that taught ours, gets 37 and can run offline on the same Mac as a fallback, but needs 17 GB of memory. Free speech and more than three voices have not been tested.

See the [architecture](docs/logic/architecture.md), [tech stack](docs/logic/tech_stack.md) and [implementation plans](docs/plans/README.md) for how it is built.

## Getting started

You need Python 3.11+ and Node 20+. Browser voice messages also need `ffmpeg`. Run the commands from the repository root.

**Backend, with stub models:**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
DEMO_STUB_MODE=1 uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**With the real models:** our two decision models and Larisa's voice (723 MB together) are stored with [Git LFS](https://git-lfs.com). Install it before you clone (`brew install git-lfs && git lfs install`), or run `git lfs pull` afterwards. To clone without them, use `GIT_LFS_SKIP_SMUDGE=1 git clone ...`. You can also train our main decision model yourself in about 4 minutes on an M1 Pro: `python -m router.teach.train`. See [live mode](backend/README.md#2-run-locally) for the packages and models it needs, then use `DEMO_STUB_MODE=0`.

**Frontend, in a second terminal:**

```bash
cd frontend
npm install
npm run dev
```

| Page | Address |
| --- | --- |
| Bank page with Larisa | `http://localhost:5173` |
| Operator page | `http://localhost:5173/operator` |
| API docs | `http://127.0.0.1:8000/docs` |

See the [backend guide](backend/README.md) for operator login, settings, database reset and integration checks.

## The problem

> In Moldova, [87.5% of people know Romanian or "Moldovan", and 68.2% know Russian](https://floresti.md/wp-content/uploads/2026/09/RPL-2024-Caracteristici-etnoculturale.pdf), but we found no banking voice assistant that understands the two mixed together and runs locally.

Moldova has [11 banks](https://range.md/ro/sectorul-bancar-al-moldovei-in-2026-digitalizare-profitabilitate-si-cota-de-piata/), and their services are increasingly digital. In the third quarter of 2026, individuals made [28.18 million mobile banking operations](https://bani.md/426-de-miliarde-de-lei-in-trei-luni-moldovenii-au-transformat-telefoanele-in-ghisee-bancare/). Customers still call a lot: maib alone handled [711,000 calls in 2025](https://www.maib.md/storage/publication/916/Raportul%20anual%20la%20situa%C8%9Bia%2031.12.2025.pdf), or about 59,000 a month. Its share of abandoned calls fell from 17.4% to 9.1%, but some customers still hang up before they get help.

The problem appears when customers speak naturally. They may say "perevod" (transfer), "cartocica" (card) or "sciot" (account) in a Romanian sentence. An ordinary assistant can misunderstand the request, so the customer has to repeat it or wait for an operator. When money is involved, a small mistake can be costly.

Existing models do not solve this automatically:

- **Russian can get worse.** A [Whisper model adapted for Romanian and English](https://huggingface.co/eek/whisper-turbo-ro-en) reached a 161.78% word error rate in Russian, compared with 5.45% for the base model.
- **Romanian costs more to process.** On six banking questions, Gemma 4 used 124 tokens in Romanian and 98 in English, which is 27% more. Mixed text took 143 tokens. For Qwen3 and Llama 3.1, the gap between Romanian and English was 44%.

The second risk is dependency. If a bank uses a foreign API, the provider controls the price, the version and the access. The bank still remains responsible for outsourced functions under the [National Bank of Moldova's ICT regulation](https://www.bnm.md/files/Regulament%20TIC.pdf).

The problem affects customers, operators, IT and security teams, and bank management. It needs more research: we found no public data on how often people mix languages when they contact their bank.

## The solution

Larisa takes questions by chat or audio message. It understands Romanian, Russian and mixed phrases. It answers only from the bank's documents and shows the source. If it is not sure, it sends the case to an operator.

### How it works

Built today: speech to text, the glossary and the choice of department or person. The document search and the generated answers are planned.

```mermaid
flowchart TD
    Chat[Chat message] --> Prep[Prepare text<br/>language, glossary, tokenization]
    Audio[Audio message] --> STT[Speech to text<br/>local Whisper]
    STT --> Prep
    Prep --> Risk{Is there a risk?<br/>fraud, personal account,<br/>credit, blocked card}
    Risk -->|yes| Operator[Operator<br/>reason, summary, documents]
    Risk -->|no| RAG[RAG search<br/>approved documents]
    RAG --> Decision{Decision<br/>clear text, good source,<br/>supported answer}
    Decision -->|confident| Answer[Answer<br/>text or voice, with source]
    Decision -->|unclear| Ask[Ask once]
    Ask --> Prep
    Decision -->|low confidence| Operator
```

1. An audio message is turned into text.
2. Larisa replaces local terms using a glossary. For example, "sciot" becomes "счёт" (account), the spelling the models were trained on.
3. The model splits the text into tokens, and the RAG system looks for the right document.
4. Larisa checks three things: the message is clear, the document is relevant, and the answer appears in the document.

In the planned product, the model that writes answers does not grade its own confidence. In today's prototype, the decision model gives a probability, and anything below 85% goes to a person. If the message is unclear, Larisa asks one question. If doubt remains, the case goes to an operator. Fraud, personal account, credit and blocked card cases go straight to an operator.

### Operator interface

Operators have a separate web interface. They see waiting cases, the summary, the reason for the transfer, the conversation and the documents found. They can take over a case, reply to the customer and close it.

### Scope

| Covered | Not covered |
| --- | --- |
| Questions about transfers, cards, fees and accounts | Payments, loan approval and voice authentication |

Larisa never asks for a PIN, CVV or SMS code.

### Technology and hardware

**Built:** two trained Whisper models, our decision model (BGE-M3 with its upper half trained by us) and the website run on a MacBook Air (M1, 8 GB) and used up to 7.9 GB of memory (7.0 GB after the test), including compressed and swapped memory. It is at the limit: a short voice message takes 25 to 31 s.

**Planned:** the full product, with answers, targets a Mac with an M1 chip and 8 GB of memory. It starts with compressed Gemma 4 E2B, a 3.1 GB file, and compressed Whisper turbo. The models take turns so they fit in memory.

- **Speech:** one user reported that Whisper turbo processes [about 5 seconds of audio per second](https://github.com/ggml-org/whisper.cpp/discussions/2645) on an 8 GB M1. With both our models and the rest of the app loaded on an 8 GB M1, speech to text took 14 to 20 seconds for 3 to 6 seconds of speech and about 27 for 27.
- **Chat without a graphics card:** on a two-core server, Gemma 4 E2B took about 7 seconds per text message. A small model can handle simple chat on an ordinary computer, but voice needs acceleration.
- **Model choice:** among the open models we checked in [GMTW-Ro](https://pmc.ncbi.nlm.nih.gov/articles/PMC13372750/), gpt-oss 20B scored 90.7% on Romanian tasks and Llama 3.1 8B scored 85.9%. Both are too large for this setup. We chose Gemma 4 E2B for its memory use and lower token count in Romanian.

### Data

We use a fictional bank and synthetic documents, written by hand or with an open model. We do not train Larisa on the answers of a closed model, so we do not depend on distillation.

### If a dependency fails

- Models and licences are stored locally, so the downloaded version stays available under its licence terms.
- If voice fails, the customer can use chat.
- If the model or server goes down, the case goes to an operator.
- Every new model passes the same tests before it is installed.

### Value proposition

| What the customer wants | What gets in the way | What Larisa offers |
| --- | --- | --- |
| To find out a fee or a step quickly | Menus and formal terms | Free-form questions, typed or spoken |
| To speak naturally | Having to choose one language | Romanian and Russian in the same phrase |
| To trust the answer | Not knowing where it comes from | Source, date and access to an employee |
| Not to repeat the problem | A transfer without context | A summary sent to the employee |

**In one sentence:** Larisa helps bank customers get verified answers in the way they speak, while the bank keeps control of its data and model.

## Users and hypotheses

### Target groups

The main group is individual customers who use Romanian and Russian in the same conversation, or who prefer speaking to searching through menus. Today they rely on calls, branches, chat, apps or help from relatives.

The second group is bank operators. They get repeated questions and have to ask the customer for context. Larisa sends them only the cases it cannot resolve, with a summary.

The buyer is the bank. It wants to respond faster without losing control of its data and model.

### User personas

- **Nina, 61, Orhei.** Her children send money to her card. She says "perevod" and "bankomat". She wants a short voice answer, and a person when she is worried.
- **Artiom, 27, Bălți.** He speaks Russian at home and Romanian at work. He types fast in both languages. He wants an answer in the evening, without a call.
- **Cristina, 34, operator in Chișinău.** She often answers the same questions. She wants to see the problem before she takes over the conversation.

### Hypotheses

| ID | Hypothesis | How we will check it | Proposed threshold |
| --- | --- | --- | --- |
| H1 | Customers mix Romanian and Russian when they talk about money | 10 conversations or spontaneous phrases | At least 6 out of 10 |
| H2 | The glossary and rules improve decisions over the plain model | At least 50 new phrases | 15 percentage points better |
| H3 | Customers accept an AI assistant if they see the source and can ask for a person | Prototype test | At least 7 out of 10 |
| H4 | The summary helps operators take over a case faster | Comparison with and without a summary | 20% less time |
| H5 | A bank prefers local control even if it requires maintenance | Interview with an IT or contact centre employee | Interest in a pilot |

**First evidence for H2:** with Russian words typed in Latin letters, the glossary raised the share of right decisions from 85% to 91%, less than the proposed 15 points. On 40 real messages it changed nothing, because people used words that are not in it yet.

## Business and market

### Business model

Larisa is a B2B product. The bank pays, and its customers use the assistant for free. Revenue comes from installation and a monthly subscription for maintenance, updates and support. The price has not been decided.

We start with a three-month pilot at one bank, for general questions only:

| Who | Responsible for |
| --- | --- |
| Contact centre | Documents and answer quality |
| Bank IT team | Server and security |
| Our team | Models, tests and glossary |

If the pilot succeeds, the bank moves to two servers and a yearly contract. We can then adapt the documents and glossary for other banks, lenders or insurers. The pilot could be funded by the bank, a grant or an innovation programme.

Cost is not the only advantage. The bank keeps control of the model, and operators have more time for difficult cases.

### Estimated cost

Larisa would cost about **40,500 lei a month** for 20,000 calls, or around 2 lei per call. The estimate covers what the [implementation plans](docs/plans/README.md) describe: transcribing the message, choosing the department and handing over to an operator. It does not include answers generated from documents (RAG).

The volume is an assumption, about a third of maib's calls. The exchange rate is [18.7461 lei to the dollar](https://www.bnm.md/ro/official_exchange_rates).

**The prototype** used the team's laptop and a free Google Colab graphics card. If the training were paid for, the plans estimate at most $17, or about 320 lei.

| Initial investment for a bank | Calculation | Lei |
| --- | --- | ---: |
| Development, integration and pilot | 2 people × 3 months × 51,200 lei (assumed duration) | 307,200 |
| Our own recordings, free of commercial restrictions | Assumption | 30,000 |
| Security audit and testing | Assumption | 100,000 |
| Two Mac mini M4 computers with 32 GB, one as a spare | 2 × [41,599 lei](https://ultra.md/tehnica-computer/mini-pc-uri/apple-mac-mini-a3238-m4-10cpu10gpu-32-gb-m4-10-core-gpu-512-gb-argintiu) | 83,200 |
| **Total** | | **520,400** |

The cost of one person is the [average gross IT salary of 41,289 lei](https://statistica.gov.md/ro/castigul-salarial-mediu-lunar-brut-si-indicele-numarului-mediu-9436_62743.html), plus the 24% employer contribution. We need our own recordings because one model in the demo was trained on non-commercial data.

| Monthly cost | Calculation | Lei |
| --- | --- | ---: |
| Development, data and audit | 437,200 ÷ 36 months | 12,150 |
| Computers | 83,200 ÷ 36 months | 2,310 |
| Electricity, maximum | 2 × [65 W](https://support.apple.com/en-my/103253) × 720 hours × [4.58 lei](https://tv8.md/2026/11/25/ultima-ora-lumina-mai-scumpa-in-republica-moldova-anre-a-aprobat-noile-tarife-pentru-premier-energy-si-fee-nord/313255) | 430 |
| Maintenance | Half-time specialist (assumption) | 25,600 |
| **Total** | | **40,500** |

**Capacity and scaling.** On a MacBook Air (M1, 8 GB), a 27-second voice message took 41 to 43 seconds from recording to reply (measured). One such computer could then process about 40 messages of that length an hour at half of its capacity (estimate). The proposed computers have 32 GB and have not been measured here.

Every computer runs the same models. A small server would keep the messages in a queue and send the next one to the first free computer. When the volume grows, the bank adds a computer without retraining the models. If the queue gets too long, messages go to an operator.

| Bank | Calls per month | Messages in the busiest hour | Computers | Monthly cost (lei) | Cost per call (lei) |
| --- | ---: | ---: | --- | ---: | ---: |
| Small | 5,000 | 17 | 1 + 1 spare | 40,500 | 8.1 |
| **Medium** | **20,000** | **67** | **1 + 1 spare** | **40,500** | **2** |
| Large, like maib | 59,000 | 197 | 1 + 1 spare | 66,100 | 1.1 |
| Very large | 150,000 | 500 | 1 + 1 spare | 66,100 | 0.4 |

We assumed one message per call and 10% of the day's calls in the busiest hour. The last two rows include a full-time specialist. The queue is not built yet, and we have not tested the speed on a Mac mini M4 or with several messages at once.

**Compared with an API.** Live transcription costs [$0.017 a minute](https://developers.openai.com/api/docs/models/gpt-live-transcribe.md). For 20,000 messages of 30 seconds, that is about 3,190 lei a month. The computers and electricity cost 2,740 lei. The difference is small, and a simpler API may be cheaper. Both options need development and maintenance, so the advantage of running locally is control, not price.

**When it pays for itself.** In our [latest test](docs/results.md), with a new voice and new phrases, Larisa was sure about 93 of 115 spoken messages, with 2 mistakes. On 40 real typed messages it was 19, with 1 mistake. The estimate below keeps a careful rate of 50%:

| Calls per month | Saving needed on each automatic call |
| --- | --- |
| 20,000 | At least 72 seconds |
| 59,000, maib's volume | At least 40 seconds |

We assumed that an operator costs 22,300 lei and talks for 110 hours a month. The calculation does not subtract the time lost on messages sent to the wrong department.

**Conclusion:** the solution makes financial sense mainly for a large bank. At 20,000 calls, saving 45 seconds per call would bring 25,400 lei a month, less than the cost of 40,500 lei. The time saved has not been measured, so the pilot must check it.

### Comparative analysis

"Not published" means we did not find the information, not that the feature is missing. The Larisa column describes the planned product.

| Feature | Larisa (planned) | ami, maib | Victoriabank chatbot | Operator |
| --- | --- | --- | --- | --- |
| Chat | Yes | [Yes](https://www.maib.md/en/maib-people/galina-vasilita-cum-transforma-ai-suportul-pentru-clienti-la-maib) | [Conversational channel](https://www.druidai.com/news/victoria-bank-druid-ai-chatbot-in-republic-of-moldova) | Depends on the bank |
| Voice | Yes | Not published | Not published | Yes |
| Romanian and Russian | Yes | [Yes, and English](https://www.maib.md/en/noutati/maib-lanseaza-ami-primul-asistent-virtual-inteligent-al-bancii) | Not published | Depends on the operator |
| Languages mixed in one phrase | Yes: 15% of words wrong on read recordings | Not published | Not published | Depends on the operator |
| Shows the source of the answer | Yes | Not published | Not published | On request |
| Handover to a person | Yes, with a summary | Yes | Not published | Already a person |
| Runs on the bank's server | Yes | Not published | Not published | Not applicable |
| Stage | Working prototype | In use | Announced in 2023 | In use |

**Conclusion:** maib already has a mature product that handles [almost 75% of requests](https://www.maib.md/en/maib-people/galina-vasilita-cum-transforma-ai-suportul-pentru-clienti-la-maib) in business support. Larisa stands out through voice, mixed languages and local control, not simply because it is a chatbot.

### SWOT

| Strengths | Weaknesses |
| --- | --- |
| Local control of data and models | Small team, and a product not yet tested with customers. On real messages our decision model is weaker than large models |
| Glossary adapted to how people speak in Moldova | The glossary does not cover every expression |
| Risky cases go to a person | More handovers at the beginning |

| Opportunities | Threats |
| --- | --- |
| Banks without a public voice assistant | maib or another provider could add voice |
| Interest in local AI | Integration and approval at a bank can take time |
| Reuse in lending and insurance | Scammers could imitate Larisa's name and voice |

## Application design

### Main processes

- Receiving a chat or audio message
- Transcribing the audio message
- Preparing and tokenizing the text
- Detecting risky cases
- Searching the documents
- Evaluating confidence
- Clarifying the request
- Generating the answer
- Transferring the case to an operator

### Secondary processes

- Managing cases in the operator interface
- Updating the bank's documents
- Updating the glossary
- Testing and replacing models
- Monitoring answers and handovers
- Handling errors and outages

### Functional requirements

| ID | Requirement |
| --- | --- |
| FR1 | Accepts text and audio messages |
| FR2 | Turns audio messages into text locally |
| FR3 | Understands Romanian, Russian and mixed phrases |
| FR4 | Uses the glossary of local terms |
| FR5 | Answers only from approved documents and shows the source |
| FR6 | Answers by text and voice |
| FR7 | Asks a single clarifying question |
| FR8 | Sends risky or uncertain cases to an operator |
| FR9 | Gives the operator a web interface with the list of cases |
| FR10 | Shows the operator the summary, reason, conversation and documents found |
| FR11 | Lets the operator take over, reply to and close a case |
| FR12 | Says from the start that Larisa is an AI assistant |

### Non-functional requirements

| ID | Requirement | Proposed target | Today |
| --- | --- | --- | --- |
| NFR1 | Local operation | The demo works with the internet turned off | Yes, no outside connections |
| NFR2 | Memory | Runs on a Mac M1 with 8 GB | Runs on 8 GB, up to 7.9 GB used; short voice messages take 25 to 31 s |
| NFR3 | Speed | At most 6 seconds in chat and 10 seconds for a short audio message | Under 2 seconds for a short audio message |
| NFR4 | Safety | Every fraud case in the test reaches an operator | Yes in our tests: from speech, 15 of 16 were recognised as fraud and the last one went to a person as unsure; 8 of 8 in real messages |
| NFR5 | Accuracy | At least 90% correct answers to covered questions | No answers yet. Right department: 94% on our phrases, 31 of 40 on real messages |
| NFR6 | Data | The demo uses only synthetic data | The demo does. The models were also trained on recordings of three people who agreed |
| NFR7 | Traceability | The model version, document and decision are recorded | Decisions are recorded |
| NFR8 | Accessibility | Every voice answer also appears as text | Answers are text only |

## Sources

<details>
<summary>Show all sources</summary>

- [Sigmoid challenge brief](docs/XMAS_FAF_Hackathon_2026_Sigmoid_Challenge.md)
- [maib: 2025 annual report](https://www.maib.md/storage/publication/916/Raportul%20anual%20la%20situa%C8%9Bia%2031.12.2025.pdf) (read in part)
- [2024 census: languages](https://floresti.md/wp-content/uploads/2026/09/RPL-2024-Caracteristici-etnoculturale.pdf)
- [National Bank of Moldova: ICT regulation](https://www.bnm.md/files/Regulament%20TIC.pdf)
- [National Bank of Moldova: official exchange rate](https://www.bnm.md/ro/official_exchange_rates)
- [Bani.md: electronic banking](https://bani.md/426-de-miliarde-de-lei-in-trei-luni-moldovenii-au-transformat-telefoanele-in-ghisee-bancare/)
- [maib: ami results](https://www.maib.md/en/maib-people/galina-vasilita-cum-transforma-ai-suportul-pentru-clienti-la-maib)
- [maib: ami launch](https://www.maib.md/en/noutati/maib-lanseaza-ami-primul-asistent-virtual-inteligent-al-bancii)
- [DRUID: Victoriabank chatbot](https://www.druidai.com/news/victoria-bank-druid-ai-chatbot-in-republic-of-moldova)
- [Whisper for Romanian and English](https://huggingface.co/eek/whisper-turbo-ro-en)
- [whisper.cpp: speed on M1](https://github.com/ggml-org/whisper.cpp/discussions/2645)
- [GMTW-Ro benchmark](https://pmc.ncbi.nlm.nih.gov/articles/PMC13372750/) (read in part)
- [Team results, measured so far](docs/results.md) and [benchmark](benchmark/README.md) (final test not done)
- [Ultra.md: Mac mini M4 price](https://ultra.md/tehnica-computer/mini-pc-uri/apple-mac-mini-a3238-m4-10cpu10gpu-32-gb-m4-10-core-gpu-512-gb-argintiu)
- [Apple: Mac mini power use](https://support.apple.com/en-my/103253)
- [OpenAI: live transcription price](https://developers.openai.com/api/docs/models/gpt-live-transcribe.md)
- [National Bureau of Statistics: salaries, Q3 2026](https://statistica.gov.md/ro/castigul-salarial-mediu-lunar-brut-si-indicele-numarului-mediu-9436_62743.html)
- [Logos Press: 24% employer contribution](https://logos-pres.md/noutati/se-vor-uniformiza-cotele-de-asigurari-sociale-in-sectorul-privat-si-in-cel-public/)
- [TV8: electricity price](https://tv8.md/2026/11/25/ultima-ora-lumina-mai-scumpa-in-republica-moldova-anre-a-aprobat-noile-tarife-pentru-premier-energy-si-fee-nord/313255) (household rate; a bank may pay a different one)
- [Range.md: number of banks](https://range.md/ro/sectorul-bancar-al-moldovei-in-2026-digitalizare-profitabilitate-si-cota-de-piata/)

</details>
