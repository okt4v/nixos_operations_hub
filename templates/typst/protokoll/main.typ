// Ein Versuchsprotokoll (Chemie, Physik, Biologie). In nvim `\ll` zeigt es beim Schreiben in zathura.
// Messwerte: in die Tabelle unten, oder als CSV daneben (messung.csv) und mit #csv eingelesen.

#let title = "TITLE"
#let author = "AUTHOR"
#let class = "CLASS"
#let subject = "Fach"
#let partners = "mit: "
#let date = datetime.today()

#set document(title: title, author: author)
#set text(lang: "de", region: "AT", size: 11pt)
#set page(paper: "a4", margin: (x: 2.2cm, y: 2.4cm), numbering: "1 / 1",
  header: context if counter(page).get().first() > 1 [#set text(9pt, fill: luma(110)); #title #h(1fr) #author])
#set par(justify: true, spacing: 1.2em)
#set heading(numbering: "1.")
#show heading: set block(above: 1.6em, below: 0.8em)
#show table.cell.where(y: 0): strong

// Kopf: wer, wann, was
#grid(columns: (1fr, auto), align: (left, right),
  text(20pt, weight: "bold", title),
  text(9pt)[#author, #class \ #subject \ #date.display("[day].[month].[year]")])
#text(9pt, fill: luma(110), partners)
#line(length: 100%, stroke: 0.5pt + luma(180))

= Fragestellung
Was soll der Versuch zeigen?

= Hypothese
Was erwartest du, und warum?

= Materialien und Chemikalien
- Geräte:
- Stoffe (mit Gefahrensymbolen):

= Durchführung
+ Erster Schritt.
+ Zweiter Schritt.

= Beobachtung
#table(columns: (auto, 1fr, 1fr), inset: 6pt, stroke: 0.5pt + luma(170),
  [Nr.], [Messgröße / Einheit], [Beobachtung],
  [1], [], [],
  [2], [], [],
)
// #let werte = csv("messung.csv")   #table(columns: werte.first().len(), ..werte.flatten())

= Auswertung
Rechnung, Diagramm, Reaktionsgleichung: $ "Zn" + 2 "HCl" -> "ZnCl"_2 + "H"_2 $

= Fehlerbetrachtung
Was hat das Ergebnis verfälscht, und wie groß ist der Fehler etwa?

= Ergebnis
Ein, zwei Sätze: Stimmt die Hypothese?
