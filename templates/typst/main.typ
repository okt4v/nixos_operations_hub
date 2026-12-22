// A paper for school (the ABA too). In nvim `\ll` compiles it as you type and shows it in
// zathura (`\lv` again, `\le` errors); else `typst watch main.typ` and `zathura main.pdf`. In nvim, tinymist
// checks as you type and formats on save.
// Typst in ten minutes: https://typst.app/docs/tutorial/

#let title = "TITLE"
#let author = "AUTHOR"
#let school = "Schule"
#let class = "Klasse"
#let teacher = "Betreuung: "

#set document(title: title, author: author)
#set text(lang: "de", region: "AT", size: 12pt) // „Anführungszeichen“, Silbentrennung
#set page(paper: "a4", margin: 2.5cm, numbering: "1")
#set par(justify: true, leading: 0.9em, spacing: 1.4em) // about 1.5 lines
#set heading(numbering: "1.1")
#show heading.where(level: 1): it => { pagebreak(weak: true); it }

// title page, without a page number
#page(numbering: none)[
  #align(center + horizon)[
    #text(22pt, weight: "bold", title)
    #v(2em)
    #text(14pt, author) \
    #class, #school \
    #teacher
    #v(2em)
    #datetime.today().display("[day].[month].[year]")
  ]
]

#outline()

= Einleitung

Text. Ein Zitat mit Seite: @beispiel[S. 12]. Eine Fußnote#footnote[So.].

= Hauptteil

== Abschnitt

$ a^2 + b^2 = c^2 $

#bibliography("refs.bib", style: "apa", title: "Literaturverzeichnis")
