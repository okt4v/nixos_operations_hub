---
name: school
description: The user's school work - what they did in lessons, what has to be known for tests, upcoming Schularbeiten and homework. Use for anything about school, a subject, studying, a test or homework, and when they tell you what they did in a lesson.
---

# School

The user is in the 7. Klasse of an Austrian AHS (Matura 2028). The study system is `learn`.

- **First run `learn brief`** (or `learn brief <subject>`): tests, what the teacher said is needed, the lessons entered, homework. Notes and cards: `~/doc/learn/<subject>/<topic>.md`.
- **They tell you what a lesson covered** ("in maths we did..."): run `learn lesson <subject> "<their words, complete, including anything said about a test>"`. It writes the notes and cards into the right topic. Photos or files: `learn lesson <subject> <file>...`. Do not write those files by hand.
- A new test date: `learn test add <YYYY-MM-DD> <subject> "<what it covers>"`.
- Only what `learn` shows is known. If a lesson or a test's content is missing, say so instead of guessing.
- Write German with ä ö ü ß. Their abschließende Arbeit: never write text for it.
