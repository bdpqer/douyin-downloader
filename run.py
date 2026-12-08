#!/usr/bin/env python3
import sys
import os
import argparse

def main():
    project_root = os.path.dirname(os.path.abspath(__file__))
    live_recorder_dir = os.path.join(project_root, 'DouyinLiveRecorder')
    ffmpeg_path = os.path.join(project_root, 'ffmpeg', 'bin')
    
    os.environ['PATH'] = ffmpeg_path + os.pathsep + os.environ.get('PATH', '')
    
    parser = argparse.ArgumentParser(
        description='抖音下载器 V2.1.0 - 支持视频/图文下载和直播录制',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  下载视频:   python run.py -u https://v.douyin.com/xxx
  录制直播:   python run.py --live https://live.douyin.com/xxx
  交互模式:   python run.py
        """
    )
    parser.add_argument('-u', '--url', action='append', help='抖音链接 (支持视频/直播)')
    parser.add_argument('-c', '--config', help='配置文件路径')
    parser.add_argument('-p', '--path', help='保存路径')
    parser.add_argument('--live', dest='is_live', action='store_true', help='强制使用直播录制模式')
    parser.add_argument('--live-quality', 
                       choices=['原画', '超清', '高清', '标清', '流畅'],
                       default='原画',
                       help='直播录制清晰度')
    parser.add_argument('--live-output', help='直播录制输出目录')
    parser.add_argument('-v', '--version', action='version', version='2.1.0')
    
    args = parser.parse_args()
    
    if args.url:
        for url in args.url:
            if 'live.douyin.com' in url or args.is_live:
                print(f"[直播录制模式] 正在启动...")
                cmd_args = ['-url', url]
                if args.live_output:
                    cmd_args.extend(['-output', args.live_output])
                import subprocess
                result = subprocess.run(
                    [sys.executable, 'main.py'] + cmd_args,
                    cwd=live_recorder_dir
                )
                return result.returncode
            else:
                sys.argv = [sys.argv[0]]
                if args.config:
                    sys.argv.extend(['-c', args.config])
                if args.path:
                    sys.argv.extend(['-p', args.path])
                sys.argv.extend(['-u', url])
                
                from cli.main import main as download_main
                download_main()
                return
    
    print("""
╔══════════════════════════════════════════════════════╗
║         抖音下载器 V2.1.0 (含直播录制)                 ║
╠══════════════════════════════════════════════════════╣
║  功能选择:                                            ║
║    [1] 下载视频/图文/作品                              ║
║    [2] 录制直播                                       ║
║    [0] 退出                                           ║
╚══════════════════════════════════════════════════════╝
    """)
    choice = input("请选择 [1/2/0]: ").strip()
    
    if choice == '1':
        from cli.main import main as download_main
        download_main()
    elif choice == '2':
        import subprocess
        subprocess.run([sys.executable, 'main.py'], cwd=live_recorder_dir)
    else:
        print("退出")
        return 0

if __name__ == '__main__':
    sys.exit(main())
