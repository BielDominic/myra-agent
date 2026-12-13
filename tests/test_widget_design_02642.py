import pathlib, unittest
R=pathlib.Path(__file__).resolve().parents[1]
def rd(p): return (R/p).read_text(encoding='utf-8')
class Design(unittest.TestCase):
 def test_clock_state_sequence_and_hide(self):
  # Cabecalho completo sempre (pos-0.26.44): mascote, MYRA+estado,
  # relogio sempre visivel (sem toggle p/ esconder), telefone,
  # minimizar, engrenagem; compacto base 340 medido nos elementos.
  js,css,main,rust=rd('src/widget-design.js'),rd('src/widget-design.css'),rd('src/main.js'),rd('src-tauri/src/lib.rs')
  self.assertIn("brand.appendChild(state);brand.after(clock)",js)
  self.assertNotIn("Mostrar horário no widget",js)
  self.assertIn("let showClock=true",js)
  self.assertIn('body[data-compact="on"]:not([data-music-player-visible="on"]) .idle-row #btn-remira{order:6;display:flex!important',css)
  self.assertIn('.widget-state{font-size:11px',css)
  self.assertIn('compact: [340, 64]',main);self.assertIn('"compact-no-clock" => (340.0, 64.0)',rust)
 def test_glass_and_play(self):
  fundo,js=rd('src/widget-fundo.js'),rd('src/widget-design.js')
  self.assertIn("cfg.blur = 16",fundo);self.assertIn("cfg.opacidade = 68",fundo)
  for x in ('play-squash','play-stretch','play-bounce','play-hold','play-dizzy','Brincar com o mascote'):
   self.assertIn(x,js+rd('src/widget-design.css'))
  self.assertIn("document.body.dataset.musicPlaying!=='on'",js)
 def test_expanded_height_follows_content_no_black_void(self):
  main,css=rd('src/main.js'),rd('src/style.css')
  self.assertIn('const teto = document.body.dataset.musicOpen === "on" ? 640 : 760;',main)
  self.assertNotIn('Math.max(160',main)
  self.assertIn('parseFloat(vs.paddingTop)',main)
  self.assertIn('height:auto!important;max-height:calc(100dvh - 12px)',rd('src/widget-design.css'))
  self.assertNotIn('Math.max(400',main)
  self.assertIn('idle: [540, 210]',main)
  self.assertIn('var(--idle-h,210px)',css)
 def test_tabs_home(self):
  self.assertIn('tabs-glass.css',rd('src/desktop.html'))
  self.assertTrue((R/'src/tabs-glass.css').exists())
if __name__=='__main__':unittest.main()
class ExpandedHeader(unittest.TestCase):
 def test_myra_small_clock_spaced_right(self):
  css=rd('src/widget-design.css')
  self.assertIn('body:not([data-compact="on"]) .view-idle .label{order:1;font-size:11px!important',css)
  self.assertIn('letter-spacing:.14em!important',css)
  self.assertIn('.widget-clock{order:3;margin-left:auto!important;padding-left:18px;font-size:14px!important',css)
class Timer(unittest.TestCase):
 def test_timer_replaces_clock_colors_pause_cancel(self):
  js,css,extras=rd('src/widget-design.js'),rd('src/widget-design.css'),rd('src/widget-extras.js')
  for x in ('myraTimer','timerStart','timerPauseToggle','timerCancel','parseTimer','cronometro','myra-widget-timer'):
   self.assertIn(x,js)
  for cor in ('verde','amarelo','laranja','vermelho'):
   self.assertIn('data-timer-color="'+cor+'"',css)
  self.assertIn('window.myraTimer.start(minutos * 60',extras)
class TimerRestart(unittest.TestCase):
 def test_restart_button_and_voice_text_command(self):
  js,main=rd('src/widget-design.js'),rd('src/main.js')
  for x in ('timer-restart','Reiniciar cronômetro','timerRestart','reinici|recomec','timerCommand','restart:timerRestart'):
   self.assertIn(x,js)
  self.assertIn('window.myraTimer?.command?.(text)',main)

class CallRedPhone(unittest.TestCase):
 def test_red_hangup_widget_compact_expanded_platform(self):
  css,main=rd('src/widget-design.css'),rd('src/main.js')
  self.assertIn('#btn-remira.is-calling',css);self.assertIn('#dc2626',css)
  self.assertIn('rotate(135deg)',css)
  self.assertIn('body[data-compact="on"][data-call="on"] .view-idle #btn-remira{display:flex!important',css)
  self.assertIn('document.body.dataset.call',main)
  desk_js,desk_css=rd('src/desktop.js'),rd('src/desktop-glass.css')
  self.assertIn('"top-wake-toggle","composer-call"',desk_js)
  self.assertIn('Encerrar chamada Hey Myra',desk_js)
  self.assertIn('#top-wake-toggle.is-calling,#composer-call.is-calling',desk_css)

class MascotFaceShapesSizes(unittest.TestCase):
 def test_face_not_pause_and_shape_proportions(self):
  orb,css=rd('src/mascot-orb.js'),rd('src/widget-design.css')
  self.assertIn('const PRESETS',orb);self.assertNotIn('width: 360',orb)
  self.assertIn('definition.face.eyeWidth = 52',orb)
  self.assertIn('definition.face.eyeHeight = 62',orb)
  # sem boca/sorriso (Gabriel): so olhos/expressoes
  self.assertNotIn('myra-orb::after',css);self.assertNotIn('.orb-fallback-mascot::after',css)
  self.assertNotIn('sorriso',css.lower())
  self.assertIn('.music-ctrl-main{background:#27272a!important',css)
  for sh in ('round','soft','compact','drop','wide','tall','large'):
   self.assertIn(sh,orb)
  self.assertIn('_withOverrides',orb)
