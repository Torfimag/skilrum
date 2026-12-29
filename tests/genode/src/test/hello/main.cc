/*
 * The smallest program of ours that runs on Genode. It proves that our source
 * code, the tool chain and the boot image fit together.
 *
 * Rights: LOG only.
 */

#include <base/component.h>
#include <base/log.h>

void Component::construct(Genode::Env &)
{
	Genode::log("Hello from our own program");
}
