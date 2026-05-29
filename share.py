#!/usr/bin/env python3
"""
缠论分析工具 - 公网访问版
运行此脚本，会生成一个公网链接，发给朋友即可访问
"""

import os
import sys
import time
import subprocess
from pyngrok import ngrok, conf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

def start_local_server():
    """启动本地服务器"""
    print("🔄 启动缠论分析服务...")
    # 检查是否已有服务运行
    result = subprocess.run(['lsof', '-ti', ':8888'], capture_output=True, text=True)
    if result.stdout.strip():
        print("✅ 服务已在运行 (端口 8888)")
        return True
    
    # 启动服务
    server_path = os.path.join(SCRIPT_DIR, 'server.py')
    try:
        # 后台启动服务
        subprocess.Popen([sys.executable, server_path], 
                        stdout=subprocess.DEVNULL, 
                        stderr=subprocess.DEVNULL)
        time.sleep(3)
        
        # 检查服务是否启动
        import urllib.request
        try:
            urllib.request.urlopen('http://localhost:8888', timeout=2)
            print("✅ 本地服务启动成功")
            return True
        except:
            print("❌ 本地服务启动失败")
            return False
    except Exception as e:
        print(f"❌ 启动失败: {e}")
        return False

def create_public_tunnel():
    """创建公网隧道"""
    print("\n🌐 创建公网访问链接...")
    
    # 设置ngrok配置
    conf.get_default().auth_token = None  # 免费版无需token
    
    try:
        # 创建隧道
        tunnel = ngrok.connect(8888, "http")
        public_url = tunnel.public_url
        print(f"✅ 公网链接创建成功！")
        print(f"\n🔗 分享链接: {public_url}")
        print(f"📱 手机/电脑均可访问")
        return public_url
    except Exception as e:
        print(f"❌ 创建公网链接失败: {e}")
        print("\n备用方案：")
        print("1. 让朋友安装相同工具")
        print("2. 使用内网穿透工具 (如 frp、zerotier)")
        return None

def generate_share_code():
    """生成分享代码"""
    print("\n📋 生成分享代码...")
    
    share_code = f"""
# ========== 缠论股票分析工具 ==========
# 访问链接: http://localhost:8888
# 或使用公网链接: {create_public_tunnel() if create_public_tunnel() else '请运行此脚本获取'}

# 使用方法：
# 1. 输入6位股票代码 (如 000001, 600519)
# 2. 点击"开始分析"
# 3. 查看标注图和大白话分析

# 功能特点：
# ✅ 自动获取K线数据
# ✅ 缠论算法自动分析
# ✅ 精准标注买卖点
# ✅ 800字大白话详细解读
# ✅ 历史记录保存
# ✅ 支持下载图表和报告

# 支持的股票：
# 6开头 - 上海交易所 (如 600519 贵州茅台)
# 0开头 - 深圳主板 (如 000001 平安银行)
# 3开头 - 创业板 (如 300750 宁德时代)
# ====================================
"""
    return share_code

def main():
    print("\n" + "="*50)
    print("📈 缠论股票分析工具 - 公网分享版")
    print("="*50)
    
    # 1. 启动本地服务
    if not start_local_server():
        print("请手动启动服务：")
        print(f"  cd {SCRIPT_DIR}")
        print("  python3 server.py")
        return
    
    # 2. 创建公网链接
    public_url = create_public_tunnel()
    
    # 3. 显示信息
    print("\n" + "="*50)
    print("🎯 使用说明")
    print("="*50)
    print("1. 本地访问: http://localhost:8888")
    if public_url:
        print(f"2. 公网访问: {public_url}")
    print("3. 输入股票代码 → 开始分析")
    print("4. 查看标注图和大白话报告")
    
    print("\n📱 分享给朋友：")
    if public_url:
        print(f"   链接: {public_url}")
        print(f"   说明: '打开这个链接，输入股票代码就能分析'")
    else:
        print("   请将整个文件夹发给朋友，并运行此脚本")
    
    print("\n⚠️  注意事项：")
    print("   • 免费ngrok链接每2小时会变化")
    print("   • 如需固定链接，请注册ngrok账号")
    print("   • 分析数据来自baostock，延迟约15分钟")
    
    # 保持运行
    print("\n🔄 服务运行中... (按 Ctrl+C 停止)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n👋 服务已停止")
        ngrok.kill()

if __name__ == "__main__":
    main()