# **Challenge: Sovereign AI on a budget**

In 2026 alone, the US government [made Anthropic switch off its two most capable models](https://fortune.com/2026/06/13/anthropic-disables-fable-mythos-export-controls-national-security-threat/) for every non-US user for almost three weeks, labs moved from forbidding distillation in their terms to [blocking it technically](https://fourweekmba.com/ai-anthropic-turns-away-revenue-to-cut-distillation-up-to-99/), and new US rules put even [remote access to cloud GPUs](https://www.akingump.com/en/insights/alerts/bis-issues-interim-final-rule-restricting-remote-access-to-advanced-semiconductors-adding-five-countries-to-advanced-computing-license-requirements-and-formally-rescinding-ai-diffusion-rule) under export control. Moldova is on the receiving end of all of it.

## **The problem**

**Moldova cannot use AI reliably on its own terms: access to big-lab models can be cut at any moment, open models are not optimised for Romanian, and local compute is too scarce to run large models or build our own.**

Labs keep their best models for their main markets and can restrict, reprice or withdraw access overnight. Anything built on them stops with them. Open-weight models reduce this risk, but others still decide what is released and under which licence. Most models are built for English, so in Romanian they answer worse and spend more tokens on the same text. Large models need hardware few organisations here own, and training our own is out of reach.

## **Your challenge**

Build a working software solution that gives Moldova more control over the AI it uses. Look at where AI is used here, or could be, and at what holds it back. Then pick one dependency or limitation and reduce it. The problem, the users and the approach are yours to choose.

**You don’t have to solve this for the whole country.** A solution that works well for one sector, one task or one group of users is welcome, and is often stronger than a generic one. If you need a starting point, you could look at questions like these:

* How could a school or university use AI for Romanian-language tasks without relying on a foreign API?  
* How could a public institution answer citizens’ questions from its own documents, on its own servers?  
* What would keep a company’s AI-based workflow running if its provider changed prices or cut access?  
* Which open models handle Romanian best, and how many tokens do they spend on it?  
* How much can a small model do on an ordinary office computer?

Use these as inspiratqion or ignore them.

## 

## 

## **Questions to guide your work**

There is no set method \- you have all the space for creation and being creative\! 

These questions may help along the way:

* Who will use your solution, and what do they rely on today?  
* What does your solution depend on, and what happens if one of those dependencies breaks? Open weights still leave licences and future releases in someone else’s hands.  
* How will you show that it works, and what it costs compared with what it replaces?

## **“Must have”s**

* **It must run.** Bring working software and a live demo. A concept on slides doesn’t count.  
* **It must serve users here.** It should work for Moldova, following local terms and specifics.  
* **It must fit local hardware.** Name what it runs on. It should be something a Moldovan school, company or public institution could realistically own or rent.  
* **Avoid relying on distillation from closed models.** Labs restrict it and increasingly block it, so a solution built on it inherits that risk.

## **Judging and Evaluation**

Each team presents and demos what it built. Technical implementation is worth 60 points and the jury’s assessment 40\. A modest solution that clearly works beats an ambitious one that only exists on slides.

| Criterion | What earns full marks | Points |
| :---- | :---- | :---- |
| **Technical implementation** |  | **60** |
| Functionality in the live demo | Runs during the live demo and does everything the team claims, with no staged or pre-recorded steps. | 25 |
| Relevance to the problem | Addresses a real need here and clearly reduces at least one dependency or limitation described in the problem. | 20 |
| Evidence of improvement | Benchmarks or measurements show how much better it is than what it replaces. The results are honest and others can reproduce them. | 15 |
| **Jury assessment** |  | **40** |
| Feasibility of implementation | A credible owner, cost and resources for putting it into real use in Moldova; the main risks are named. | 12 |
| Long-term sustainability | A realistic path from prototype to lasting use, including who maintains it and how it grows. | 8 |
| Potential impact | It would make a clear difference for people or organisations in Moldova if adopted. | 10 |
| Presentation quality and clarity | The problem, solution, evidence and trade-offs come across clearly and within the time limit. | 10 |

