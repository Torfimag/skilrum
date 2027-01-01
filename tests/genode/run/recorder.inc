#
# Writes down what Genode itself says about the programs that run, for tools/rights.py.
#
# An init can report about its programs, but the first one has the kernel as its parent and
# nobody to report to. So there is one more around everything, and the one that is usually
# the first is here called "system". It has the same configuration as it always has, and
# what is added to be able to report. Beside it are the recorder, which gets the reports,
# and a clock, because an init cannot report without one.
#

set recorded "yes"

proc install_recorded { config } {
	install_text system.config $config

	# the one around everything has nobody to report to
	set ::recorded "no"
	install_config "config[parent_provides][start_timer]
+ start recorder | caps: 200 | ram: 8M
  + binary test-recorder
  + provides | + service Report
  + config
  + route[modules { ld.lib.so test-recorder }]
    + service TRACE | + parent | label:[own recorder]
+ start system | caps: 5000 | ram: 256M
  + binary init
  + route
    + service ROM | label: config | + parent | label: system.config
    + service Report | + child recorder
    + service Timer | label: | + child timer
    + any-service | + parent
-
"}
