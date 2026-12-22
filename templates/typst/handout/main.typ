// Ein Handout zum Referat: eine Seite, höchstens zwei. In nvim `\ll` zeigt es beim Schreiben.

#let title = "TITLE"
#let author = "AUTHOR"
#let class = "CLASS"
#let subject = "Fach"
#let date = datetime.today()

#set document(title: title, author: author)
#set text(lang: "de", region: "AT", size: 10.5pt)
#set page(paper: "a4", margin: (x: 1.8cm, y: 1.6cm),
  header: [#set text(8.5pt, fill: luma(110)); #author, #class #h(1fr) #subject · #date.display("[day].[month].[year]")])
#set par(justify: true, spacing: 0.9em)
#show heading.where(level: 2): it => block(above: 1.2em, below: 0.6em, text(12pt, weight: "bold", it.body))
#let note(body) = block(width: 100%, inset: 10pt, radius: 4pt, fill: luma(240), body)

#align(center, text(22pt, weight: "bold", title))
#align(center, text(11pt, fill: luma(90))[Worum es geht, in einem Satz.])
#v(0.6em)

#columns(2, gutter: 1.2cm)[
  == Überblick
  - Erster Punkt
  - Zweiter Punkt
  - Dritter Punkt

  == Wichtige Begriffe
  #table(columns: (auto, 1fr), stroke: none, inset: (x: 0pt, y: 4pt), column-gutter: 10pt,
    [*Begriff*], [Erklärung in wenigen Worten.],
    [*Begriff*], [Erklärung.],
  )

  #colbreak()
  == Zahlen und Fakten
  - 1914–1918: Beispiel

  == Zum Merken
  #note[Die drei Dinge, die nach dem Referat bleiben sollen.]

  == Quellen
  #set text(9pt)
  - Autor, Titel, Jahr.
  - Website, abgerufen am #date.display("[day].[month].[year]").
]
