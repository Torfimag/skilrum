#
# A window on a screen, for the scripts that need one. The programs that are ours get
# what docs/rattighetskarta.md says, by the names it uses, and nothing else.
#
# The screen, the mouse and the keyboard are played by the program "desk", so there are
# no drivers. Everything else is the same programs as in Sculpt OS.
#

source [file dirname [info script]]/common.inc

# a font server with two fonts and nothing else, for one program
proc font_server { name client } { return "
+ start $name | caps: 150 | ram: 4M | priority: -1
  + binary vfs
  + provides | + service File_system
  + config
    + vfs
      + rom VeraMono.ttf
      + rom Vera.ttf
      + dir font
        + dir title      | + ttf regular | path: /Vera.ttf     | size_px: 18 | cache: 256K
        + dir text       | + ttf regular | path: /Vera.ttf     | size_px: 14 | cache: 256K
        + dir annotation | + ttf regular | path: /Vera.ttf     | size_px: 11 | cache: 256K
        + dir monospace  | + ttf regular | path: /VeraMono.ttf | size_px: 14 | cache: 256K
    + policy | label_prefix: $client | root: /font
  + route[modules { ld.lib.so vfs vfs.lib.so vfs_ttf.lib.so libc.lib.so libm.lib.so Vera.ttf VeraMono.ttf }][own $name]" }

set font_modules { vfs vfs.lib.so vfs_ttf.lib.so libc.lib.so libm.lib.so Vera.ttf VeraMono.ttf }

#
# How 'inner' guards a program. It asks ten times a second if the program is alive, and
# starts it again when too many answers are missing. A program that waits for a session,
# or is busy with something else, does not answer.
#
proc watched { skipped } { return "
  + heartbeat | restart_after_skipped: $skipped" }

#
# The viewer gets one processor, the last one, together with everything it starts (BR203).
# The map is larger than any computer. The kernel shrinks it to the real one, and then this
# place is always one single processor, also where each core counts as two.
#
set processors "width: 64 | height: 2"
set last_processor "
  + affinity | xpos: 63 | ypos: 1"

# The viewer. "view" is the helper that draws. It is a child of the viewer, which can
# only hand on what is listed here.
set viewer_modules { viewer dialog.lib.so sandbox.lib.so menu_view menu_view_style.tar vfs.lib.so libc.lib.so libm.lib.so libpng.lib.so zlib.lib.so }
proc viewer { } { return "
+ start viewer | caps: [given VIEWER_CAPS] | ram: [given VIEWER_RAM] | priority: -1
  + binary viewer$::last_processor[watched 20]
  + config
  + route[modules [concat ld.lib.so $::viewer_modules]]
    + service ROM | label: file | + child broker | label: viewer
    + service File_system | label_prefix: font -> | + child viewer_font | identity: viewer
    + service Gui | + parent | label: viewer
    + service Timer | + parent | label: viewer[own viewer]
    + service PD  | label: view | + parent
    + service CPU | label: view | + parent
    + service LOG | label: view | + parent" }

# The program that plays the broker
proc broker { config } { return "
+ start broker | caps: 150 | ram: 6M
  + binary test-broker
  + provides | + service ROM
  + config $config
  + route[modules { ld.lib.so test-broker content }]
    + service Timer | + parent | label: broker[own broker]" }

#
# The inner init, which gets only what the programs in it need, by name, and a clock of its
# own for the heartbeat. It asks for that one without a name. 'services' is for what only
# some of the scripts have.
#
proc inner { programs text modules {services ""} } {
	set named ""
	foreach program $programs { foreach service { PD CPU LOG } { append named "
    + service $service | label: $program | + parent" } }

	# a window or a clock only for the programs that are given one in 'text', by name
	foreach { service server } { Gui nitpicker  Timer timer } {
		set pattern "service $service \\| \\+ parent \\| label: (\\S+)"
		foreach { all program } [regexp -all -inline $pattern $text] { append named "
    + service $service | label: $program | + child $server" } }

	set config "config | prio_levels: 2[recording $::report]
+ heartbeat | rate_ms: 100
+ affinity-space | $::processors
+ parent-provides
  + service ROM
  + service PD
  + service CPU
  + service LOG
  + service Timer
  + service Gui
  + service File_system[recording {
  + service Report}]$text"
	install_text inner.config "$config\n-\n"
	return "
+ start inner | caps: 2000 | ram: 64M
  + binary init
  + route[modules [lsort -unique [concat ld.lib.so init $modules]]]
    + service ROM | label: config | + parent | label: inner.config$named$services
    + service Timer | label: | + child timer[recording {
    + service Report | label: state | + parent}][own inner]" }

#
# The screen server. FOCUS is what the viewer's windows are allowed. With "none" it
# never gets a key press (rule R19).
#
proc nitpicker { } { return "
+ start nitpicker | caps: 300 | ram: 12M
  + binary nitpicker
  + provides
    + service Gui
    + service Capture
    + service Event
  + config
    + capture | + default-policy
    + event
    + background | color: #000000
    + domain viewer | layer: 3 | content: client | label: no | hover: always | focus: [given FOCUS]
    + policy | label: inner -> viewer | domain: viewer
  + route[modules { ld.lib.so nitpicker }]
    + service Timer | + child timer[own nitpicker]" }

# The screen, the mouse, the keyboard and the user. 'steps' is what they do.
proc desk { steps } { return "
+ start desk | caps: 150 | ram: 8M
  + binary test-desk
  + config | width: 720 | height: 640$steps
  + route[modules { ld.lib.so test-desk }]
    + service Capture | + child nitpicker
    + service Event | + child nitpicker
    + service Timer | + child timer[own desk]" }

# Everything that Genode Labs has signed, also what a window needs. Genode's own tool
# for this wants to have packages that are only used when the parts are compiled.
proc install_window_parts { } {
	install_genode
	foreach folder [given WINDOW_PARTS] {
		foreach part [glob $folder/*] {
			file copy -force $part [run_dir]/genode/ } } }

# a file that becomes a boot module as it is, whatever it holds
proc install_file { name path } { file copy -force $path [run_dir]/genode/$name }
