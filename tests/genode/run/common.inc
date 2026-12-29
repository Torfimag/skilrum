#
# Shared by our run scripts. They only assemble a boot image. Starting QEMU and
# judging the log is done by tools/layer2.py.
#

# value given by the conductor. A missing value is an error, not an empty text.
proc given { name } {
	if {![info exists ::env($name)]} {
		puts stderr "Error: $name is not set. Run './test 2' instead."
		exit 1
	}
	return $::env($name)
}

# write a text that becomes a boot module
proc install_text { name text } {
	set fh [open [run_dir]/genode/$name "WRONLY CREAT TRUNC"]
	puts -nonewline $fh $text
	close $fh
}

# kernel, dynamic linker, timer and init, as signed by Genode Labs
proc install_genode { } {
	import_from_depot genodelabs/src/base-hw-pc/[given GENODE_BASE_HW_PC] \
	                  genodelabs/src/init/[given GENODE_INIT] }

# what the kernel offers to init, which hands it on only where a route says so
proc parent_provides { } { return {
+ parent-provides
  + service ROM
  + service PD
  + service CPU
  + service LOG
  + service RM
  + service IO_MEM
  + service IO_PORT
  + service IRQ
  + service TRACE} }

#
# Start one program with the least it needs to exist: its own binary and the
# dynamic linker, memory, threads and a log. 'routes' is added to that. There is
# no default route, so anything not listed is refused.
#
# The log route names one session, the one every program gets at its start. If a
# program could open more, it could choose their names, and with a line feed in
# the name it could write lines that seem to come from another program.
#
# A program without a config stops at once, so it gets one even if it is empty.
#
# 'core' puts it on a certain processor core. That needs 'affinity_space' first.
#
proc start { name binary {routes ""} {config ""} {provides ""} {core ""} } {
	if {$config != ""} { set config " $config" }
	if {$provides != ""} { set provides "
  + provides | + service $provides" }
	if {$core != ""} { set core "
  + affinity | xpos: $core | width: 1" }
	return "
+ start $name | caps: 120 | ram: 4M
  + binary $binary$core$provides
  + config$config
  + route
    + service ROM | unscoped_label: ld.lib.so | + parent
    + service ROM | unscoped_label: $binary | + parent
    + service PD  | + parent
    + service CPU | + parent
    + service LOG | unscoped_label: $name | + parent$routes" }

proc start_timer { } { return [start timer timer "
    + service IO_PORT | + parent
    + service IO_MEM  | + parent
    + service IRQ     | + parent" "" Timer] }

# how many processor cores init may place programs on
proc affinity_space { cores } { return "
+ affinity-space | width: $cores | height: 1" }

#
# Start an init with a configuration of its own. It gets what its programs need and
# no more: the ROM modules in 'modules', and one log session for each program in
# 'programs', named after it. A new name would let a program write in the name of
# another.
#
proc start_init { name config modules programs } {
	set routes ""
	foreach module $modules { append routes "
    + service ROM | label_last: $module | + parent" }
	foreach program $programs { append routes "
    + service LOG | label: $program | + parent" }
	regsub -all {\n} $config "\n    " config
	set result [start $name init "
    + service ROM | label_last: ld.lib.so | + parent$routes
    + service Timer | + child timer" $config]
	# only its own quota, which comes first, and not those of its programs
	regsub {caps: 120 \| ram: 4M} $result "caps: 1000 | ram: 32M" result
	return $result
}
