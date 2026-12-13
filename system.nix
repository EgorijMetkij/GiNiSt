{
  name = "ginist-voice-multiorchestrator";
  version = "2.0.0";

  platforms = {
    termux = {
      arch = "aarch64-linux-termux";
      package_manager = "pkg";
      packages = [ "python" "git" "ffmpeg" "sing-box" "yazi" "termux-api" "android-tools" ];
      services = {
        vpn = "services/vpn_manager.py";
        web = "services/web_server.py";
      };
      skills = [ "skills/fs_bridge.py" "skills/net_autonomy.py" "skills/device_control.py" ];
      core = [ "core/env_detector.py" "core/memory_engine.py" "core/voice_ui.py" "core/agent.py" ];
    };

    wsl2 = {
      arch = "x86_64-linux-wsl";
      package_manager = "nix";
      packages = [ "python3" "git" "ffmpeg" "sing-box" "yazi" ];
      services = {
        vpn = "services/vpn_manager.py";
        web = "services/web_server.py";
      };
      skills = [ "skills/fs_bridge.py" "skills/net_autonomy.py" "skills/device_control.py" ];
      core = [ "core/env_detector.py" "core/memory_engine.py" "core/voice_ui.py" "core/agent.py" ];
    };

    linux = {
      arch = "x86_64-linux";
      package_manager = "nix";
      packages = [ "python3" "git" "ffmpeg" "sing-box" "yazi" ];
      services = {
        vpn = "services/vpn_manager.py";
        web = "services/web_server.py";
      };
      skills = [ "skills/fs_bridge.py" "skills/net_autonomy.py" "skills/device_control.py" ];
      core = [ "core/env_detector.py" "core/memory_engine.py" "core/voice_ui.py" "core/agent.py" ];
    };

    windows = {
      arch = "x86_64-windows";
      package_manager = "winget";
      packages = [ "Python.Python.3.12" "Git.Git" "Gyan.FFmpeg" ];
      services = {
        vpn = "services/vpn_manager.py";
        web = "services/web_server.py";
      };
      skills = [ "skills/fs_bridge.py" "skills/net_autonomy.py" ];
      core = [ "core/env_detector.py" "core/memory_engine.py" "core/voice_ui.py" "core/agent.py" ];
    };
  };
}
