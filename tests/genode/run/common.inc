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

# write a text that becomes a boot module. There is also a copy beside the run directory,
# which Genode's tool empties. tools/genode.py reads it from there.
proc install_text { name text } {
	foreach path [list [run_dir]/genode/$name [run_dir].$name] {
		set fh [open $path "WRONLY CREAT TRUNC"]
		puts -nonewline $fh $text
		close $fh
	}
}

# kernel, dynamic linker, timer and init, as signed by Genode Labs
proc install_genode { } {
	import_from_depot genodelabs/src/base-hw-pc/[given GENODE_BASE_HW_PC] \
	                  genodelabs/src/init/[given GENODE_INIT] }

# text that is only there when Genode's own report is written down, see recorder.inc
set recorded "no"
proc recording { text } { return [expr {$::recorded == "yes" ? $text : ""}] }

# what an init is to report about its programs
set report "
+ report | requested: yes | provided: yes | session_args: yes | child_ram: yes | child_caps: yes | delay_ms: 500 | buffer: 64K"

# what the kernel offers to init, which hands it on only where a route says so
proc parent_provides { } { return "[recording $::report]
+ parent-provides
  + service ROM
  + service PD
  + service CPU
  + service LOG
  + service RM
  + service IO_MEM
  + service IO_PORT
  + service IRQ
  + service TRACE[recording "
  + service Report"]" }

# one ROM module each, by name
proc modules { names } {
	set routes ""
	foreach name $names { append routes "
    + service ROM | label_last: $name | + parent" }
	return $routes }

#
# Memory, threads and a log, all of them the one that every program gets at its start. A
# second session with another name is refused. If a program could open more logs, it could
# choose their names, and with a line feed in the name it could write lines that seem to
# come from another program.
#
proc own { name } { return "
    + service PD  | unscoped_label: $name | + parent
    + service CPU | unscoped_label: $name | + parent
    + service LOG | unscoped_label: $name | + parent" }

#
# Start one program with the least it needs to exist: its own binary and the
# dynamic linker, memory, threads and a log. 'routes' is added to that. There is
# no default route, so anything not listed is refused.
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
  + route[modules [list ld.lib.so $binary]][own $name]$routes" }

# Genode's clock for this kernel, which asks the kernel for the time and needs no hardware
proc start_timer { } { return [start timer timer "" "" Timer] }

# how many processor cores init may place programs on
proc affinity_space { cores } { return "
+ affinity-space | width: $cores | height: 1" }

#
# Start an init with a configuration of its own. It gets what its programs need and
# no more: the ROM modules in 'names', and for each program in 'programs' memory, threads
# and a log, named after it. A new name would let a program write in the name of another.
#
proc start_init { name config names programs } {
	set routes [modules $names]
	foreach program $programs { foreach service { PD CPU LOG } { append routes "
    + service $service | label: $program | + parent" } }
	regsub -all {\n} $config "\n    " config
	set result [start $name init "$routes
    + service Timer | + child timer" $config]
	# only its own quota, which comes first, and not those of its programs
	regsub {caps: 120 \| ram: 4M} $result "caps: 1000 | ram: 32M" result
	return $result
}
