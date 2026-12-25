# OutageNet

**Resident Outage Detection and Communication System for Gated Residential Colonies**

When power or water fails in a large gated colony, residents can't tell whether the fault is their own, their block's, or colony-wide. Everyone phones the office at once, and a rumour reaches WhatsApp an hour or two later. OutageNet turns those calls into one verified signal: residents report with one tap, a density-based detection engine classifies the scope, and only the affected blocks are notified.

## Features

**Incident detection (core)**
- One-tap outage and security reporting, with the block taken automatically from the resident's household
- DBSCAN-style clustering by block and time window, with no training data needed
- Scope classification: household fault, block-level outage, or colony-wide outage
- Block-targeted push notifications and a per-event comment thread
- Active-threat flag for security reports that pages the office immediately
- Predictive weather advisories from a daily forecast check
- Outage history, reliability dashboard, and restoration-time estimates
- Sparky, a RAG chatbot answering questions from the colony's own event log, with sources cited

**Colony administration**
- Verified onboarding: the office loads the household register, owners redeem single-use email invitations
- Resident profiles: family members, vehicles, emergency contacts, documents
- Monthly maintenance billing with slab-based tax and online payment
- Community events and facility booking
- Committee elections: one household, one vote per position
- Notifications centre with per-category mute, separate from incident alerts

## Tech Stack

| Layer | Technology |
|---|---|
| Mobile app | React Native (Android + iOS) |
| Admin panel | Next.js, Tailwind CSS |
| Backend | Python, FastAPI, SQLAlchemy, Pydantic |
| Database | PostgreSQL |
| Jobs | Redis, Celery |
| Notifications | Firebase Cloud Messaging (topic per block) |
| Detection | Spatiotemporal density clustering (DBSCAN-style) |
| Chatbot | Retrieval-augmented generation over the event log |
| Deployment | Docker, Nginx, Linux |

## Repository

| Folder | Holds |
|---|---|
| `backend` | FastAPI server, workers, database migrations and tests ([how to run it](backend/README.md)) |
| `.github/workflows` | Checks run on every pull request |

## Milestones

| # | Due | Focus |
|---|---|---|
| 1 | 22 Jan 2027 | Foundation: schema, FastAPI, CI, onboarding |
| 2 | 5 Mar 2027 | Detection engine and incident model |
| 3 | 16 Apr 2027 | Notifications, comment threads, chatbot, admin panel |
| 4 | 28 May 2027 | Mobile client |
| 5 | 18 Jun 2027 | Pilot, evaluation, hardening |

## Team

University of Central Punjab (UCP), group F26SE055

- Aqif Ahmed (Scrum Master, Backend Lead)
- Danish Hamid (Admin Panel Lead)
- Tayyab Sarwar (Mobile Lead)
- Advisor / Product Owner: Miss Hafiza Maria Kiran

## Process

Scrum with 2-week sprints, tracked in Jira. Each issue has its own branch, named after the issue key, and is merged into `main` through a pull request. Each milestone ends with a tagged release.
