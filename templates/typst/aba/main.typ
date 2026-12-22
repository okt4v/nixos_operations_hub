// Die abschließende Arbeit (ABA). Formales nach den Vorgaben deiner Schule: prüfe Ränder, Schrift und Umfang dort.
// In nvim `\ll` zeigt sie beim Schreiben, `\le` die Fehler. Kapitel in eigenen Dateien: #include "kapitel/1.typ".
// learn begleitet sie (learn aba, die Seite ABA im learn-Fenster): Claude fragt dort nach, schreibt aber nichts für dich.

#let title = "TITLE"
#let subtitle = "Untertitel"
#let author = "AUTHOR"
#let class = "CLASS"
#let school = "SCHOOL"
#let teacher = "Betreuungsperson"
#let due = "Abgabedatum"

#set document(title: title, author: author)
#set text(lang: "de", region: "AT", size: 12pt)
#set page(paper: "a4", margin: (left: 3cm, right: 2.5cm, y: 2.5cm))
#set par(justify: true, leading: 0.9em, spacing: 1.4em, first-line-indent: 0em)
#set heading(numbering: "1.1")
#show heading.where(level: 1): it => { pagebreak(weak: true); v(1em); it; v(0.5em) }
#set figure(gap: 0.8em)
#show figure.caption: set text(10pt)

// Deckblatt
#page(numbering: none, align(center)[
  #text(12pt, school)
  #v(1fr)
  #text(13pt, upper[Abschließende Arbeit])
  #v(1.2em)
  #text(24pt, weight: "bold", title) \
  #v(0.4em)
  #text(14pt, subtitle)
  #v(1fr)
  #grid(columns: (auto, auto), gutter: 0.8em, align: (right, left),
    [Verfasst von], author, [Klasse], class, [Betreuung], teacher, [Abgabe], due)
  #v(2em)
])

// Vorspann, römisch nummeriert
#set page(numbering: "I")
#counter(page).update(1)

#heading(numbering: none, outlined: false)[Abstract]
Worum es geht, wie du vorgegangen bist, was herauskam: etwa 1000 Zeichen.

#heading(numbering: none, outlined: false)[Vorwort]
Optional: wie du zum Thema kamst, Dank.

#outline(title: "Inhaltsverzeichnis", indent: auto)

// Hauptteil, arabisch nummeriert
#set page(numbering: "1")
#counter(page).update(1)

= Einleitung
Forschungsfrage, Aufbau der Arbeit, Methode.

= Hauptteil
== Abschnitt
Ein Zitat mit Seite: @beispiel[S. 12].

#figure(rect(width: 60%, height: 3cm, stroke: 0.5pt), caption: [Eine Abbildung (Quelle: …)]) <abb1>
Wie @abb1 zeigt, …

= Fazit
Die Antwort auf die Forschungsfrage, und was offen bleibt.

#set heading(numbering: none)
#bibliography("refs.bib", style: "apa", title: "Literaturverzeichnis")
#outline(title: "Abbildungsverzeichnis", target: figure.where(kind: image))

= Verwendete Hilfsmittel
Welche Werkzeuge, auch KI, wofür verwendet wurden (dein AI_LOG.md hält es fest).

= Selbstständigkeitserklärung
Ich erkläre, dass ich diese Arbeit selbstständig verfasst, keine anderen als die angegebenen Quellen und Hilfsmittel
benutzt und alle wörtlich oder sinngemäß übernommenen Stellen als solche kenntlich gemacht habe.

#v(3em)
#grid(columns: (1fr, 1fr), gutter: 2em,
  [#line(length: 80%) Ort, Datum], [#line(length: 80%) #author])
