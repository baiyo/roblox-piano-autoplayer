% One symbol per page. test_symbol_sheets.py reads symbols.pdf, which is made with:
%   lilypond -dno-point-and-click --pdf symbols.ly
\version "2.24.0"
#(set-global-staff-size 20)
\paper { indent=0 tagline=##f }

% arpeggios
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 <c' e' g' c''>2\arpeggio \arpeggioArrowDown <c' e' g' c''>2\arpeggio \arpeggioArrowUp <c' e' g' c''>2\arpeggio \arpeggioBracket <c' e' g' c''>2\arpeggio } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% articulations_above
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4-. d''-! e''-- f''-> c''-^ d''-_ e''->-. f''-^-. } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% articulations_below
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c'4-. d'-! e'-- f'-> c'-^ d'-_ e'->-. f'-^-. } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% breath_mark
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 d''\breathe e'' f'' c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% breve_and_longa
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \cadenzaOn c''\breve \bar "|" c''\longa \bar "|" c''\maxima \bar "|" } \new Staff { \clef bass \cadenzaOn c\breve c\longa c\maxima } >> }
}

% dal_segno_al_coda
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''2 d'' \mark \markup{\musicglyph #"scripts.segno"} e'' f'' g'' a''^"To Coda" b'' c'''_"D.S. al Coda" \bar "||" \mark \markup{\musicglyph #"scripts.coda"} d'' e'' } \new Staff { \clef bass c1 c c c c } >> }
}

% delayed_turn
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 <<{ g''2 } { s4 s16 s\turn s8 }>> e''4 c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% fermata_on_barline
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 d'' e'' f'' \once\override Score.RehearsalMark.break-visibility=##(#t #t #t) \mark \markup { \musicglyph #"scripts.ufermata" } c''1 } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% ghost_notes
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 \xNote d'' e'' \xNote { f''8 g'' } \xNote c''2 d''2 } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% glissando
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''2\glissando c''' c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% grace_runs
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 \grace { e''16 f'' } d''4 e''\slashedGrace f''8 f''4 \afterGrace d''1\trill { c''16 d'' } c''1 } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% long_rests
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \compressEmptyMeasures c''4 d'' e'' f'' R1*5 g''1 R1*15 a''1 } \new Staff { \clef bass \compressEmptyMeasures c4 g c g R1*5 c4 g c g R1*15 c4 g c g } >> }
}

% mordent
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 d''\mordent e''2 c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% niente_hairpins
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \override Hairpin.circled-tip = ##t c''4\< d'' e'' f''\f c''4\> d'' e'' f''\! } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% octave_clefs
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \clef "treble_8" c'4 d' \clef "treble^8" c''' d''' \clef "bass_8" c, d, \clef "treble^15" c'''' d'''' \clef "treble_15" c d \clef "bass^8" c' d' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% octave_lines
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \ottava #1 c'''4 d''' e''' f''' \ottava #2 c''''4 d'''' e'''' f'''' \ottava #0 c''1 \ottava #-1 c'4 d' e' f' \ottava #-2 c4 d e f \ottava #0 c''1 } \new Staff { \clef bass c1 c c c c c } >> }
}

% pedal_brackets
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \set Staff.pedalSustainStyle = #'bracket c''4\sustainOn d'' e''\sustainOff\sustainOn f'' c''\sustainOff d''2.  } \new Staff { \clef bass \set Staff.pedalSustainStyle = #'bracket c4\sustainOn d e\sustainOff\sustainOn f c\sustainOff d2. } >> }
}

% percussion_clef
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \clef percussion c'4 d' e' f' c'1 } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% quarter_tones
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 ceh''4 cih'' ceseh'' cisih'' c''1 } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% slashed_turn
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 d''\slashturn e''2 c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% tied_grace_notes
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 \grace e''8~ <e'' g''>4 \slashedGrace e''8~ e''2 d''1 } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% tremolo
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''2:16 d''4:32 e'' <c'' e'' g''>2:32 d''2 } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% trill_with_sharp
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 f''^\markup{ \musicglyph #"scripts.trill" \fontsize#-3 \sharp } e''2 c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% tuplets
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \tuplet 10/8 { c''32 d'' e'' f'' g'' a'' g'' f'' e'' d'' } \tuplet 11/8 { c''32 d'' e'' f'' g'' a'' g'' f'' e'' d'' c'' } \tuplet 13/8 { c''32 d'' e'' f'' g'' a'' g'' f'' e'' d'' c'' d'' e'' } c''4 \tuplet 3/2 { c''4 d'' e'' } \tuplet 6/4 { c''8 d'' e'' f'' g'' a'' } } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% turn
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 d''\turn e''2 c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% two_bar_simile
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \repeat percent 2 { c''4 d'' e'' f'' g'' f'' e'' d'' } c''1 } \new Staff { \clef bass c4 g c g c g c g c g c g c g c g c g c g } >> }
}

% two_note_tremolo
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 \repeat tremolo 4 { c''16 e'' } g''2 \repeat tremolo 8 { c''16 e'' } } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% una_corda
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''1\unaCorda e'' d''\treCorde f'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}

% upper_mordent
\bookpart {
  \score { \new PianoStaff << \new Staff { \tempo 4=100 c''4 d''\prall e''2 c'''4 b'' a'' g'' } \new Staff { \clef bass c4 g c g c g c g } >> }
}
