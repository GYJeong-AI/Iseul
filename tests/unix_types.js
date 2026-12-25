// Run only in tests/unix_types.sh. No desktop or session bus is used.
import Gio from 'gi://Gio';
if(ARGV[0]!=='plain') {
    const {default: U}=await import('gi://GioUnix');
    print('Named '+U.InputStream.$gtype+' / '+U.OutputStream.$gtype);
    if(ARGV[0]==='instantiate') {
        const input=new U.InputStream({fd:0,close_fd:false});
        const output=new U.OutputStream({fd:1,close_fd:false});
        print(input.constructor.name,output.constructor.name);
    }
}
const cmd=Gio.Subprocess.new(['/usr/bin/true'],Gio.SubprocessFlags.STDIN_PIPE|Gio.SubprocessFlags.STDOUT_PIPE);
const stream=cmd.get_stdout_pipe();
const other=cmd.get_stdin_pipe();
print('Actual streams',stream.constructor.name,other.constructor.name);
cmd.wait_check(null);
