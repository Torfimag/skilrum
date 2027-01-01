#
# The real file broker, and the folder that it reads from.
#
# The folder is a file system of its own, in one file with a disk image. "disk" makes a
# disk of the image and "documents" reads the files on it. Both are programs from Genode,
# and only "disk" can reach the image. In these tests the image is a boot module.
#

source [file dirname [info script]]/window.inc

proc folder { } { return "
+ start disk | caps: 200 | ram: 8M
  + binary vfs_block
  + provides | + service Block
  + config
    + vfs | + rom folder.raw
    + policy | label: documents -> | file: /folder.raw | block_size: 512 | writeable: no
  + route[modules { ld.lib.so vfs_block vfs.lib.so folder.raw }][own disk]
+ start documents | caps: 300 | ram: 32M
  + binary vfs
  + provides | + service File_system
  + config
    + vfs | + rump | fs: ext2fs | ram: 16M | writeable: no
    + policy | label: inner -> broker -> / | root: /
  + route[modules { ld.lib.so vfs vfs.lib.so vfs_rump.lib.so rump.lib.so rump_fs.lib.so libc.lib.so libm.lib.so }]
    + service Block | + child disk
    + service Timer | + child timer
    + service RM | + parent[own documents]" }

# in the place of the two programs above, a file server that says things that are not true
proc liar { lie text } { return "
+ start documents | caps: 150 | ram: 4M
  + binary test-liar
  + provides | + service File_system
  + config | lie: $lie | text: $text
  + route[modules { ld.lib.so test-liar }]
    + service Timer | + child timer[own documents]" }

# what "inner" may use of it, and nobody else in it than the broker
set folder_service "
    + service File_system | label: broker -> / | + child documents"

# the broker, as docs/rattighetskarta.md says, or a program that has taken its place
proc file_broker { {binary broker} } { return "
+ start broker | caps: [given BROKER_CAPS] | ram: [given BROKER_RAM][expr {[given BROKER_WATCHED] == "yes" ? [watched 2] : ""}]
  + binary $binary
  + provides | + service ROM
  + config | take_back_after_ms: [given TAKE_BACK]
  + route[modules [list ld.lib.so $binary]]
    + service File_system | label: documents -> / | + parent | label: broker -> /
    + service Timer | + parent | label: broker[own broker]" }
