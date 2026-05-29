#!/usr/bin/env python3
"""
缠论分析 Web 服务端
运行方式: python3 server.py
访问: http://localhost:8888
"""

import os
import sys
import json
import base64
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timedelta

import baostock as bs
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['font.family'] = ['Songti SC', 'STHeiti', 'Arial Unicode MS', 'sans-serif']
matplotlib.rcParams['axes.unicode_minus'] = False
import matplotlib.pyplot as plt
import matplotlib.patches as patches

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ==================== 缠论算法 ====================

def merge_klines(klines):
    if len(klines) < 2: return klines
    merged = [klines[0]]
    for i in range(1, len(klines)):
        prev = merged[-1]; curr = klines[i]
        prev_dir = 1 if curr['close'] >= curr['open'] else -1
        if max(prev['high'], curr['high']) <= min(prev['low'], curr['low']) or max(prev['low'], curr['low']) >= min(prev['high'], curr['high']):
            if prev_dir == 1:
                merged[-1] = {'date':prev['date'],'open':prev['open'],'high':max(prev['high'],curr['high']),'low':max(prev['low'],curr['low']),'close':prev['close'] if prev['high']==max(prev['high'],curr['high']) else curr['close']}
            else:
                merged[-1] = {'date':prev['date'],'open':prev['open'],'high':min(prev['high'],curr['high']),'low':min(prev['low'],curr['low']),'close':prev['close'] if prev['low']==min(prev['low'],curr['low']) else curr['close']}
        else: merged.append(curr)
    return merged

def find_fenxing(klines):
    fx = []
    for i in range(1, len(klines)-1):
        l,m,r=klines[i-1],klines[i],klines[i+1]
        if m['high']>l['high'] and m['high']>r['high']: fx.append({'type':'顶分型','index':i,'price':m['high'],'date':m['date']})
        elif m['low']<l['low'] and m['low']<r['low']: fx.append({'type':'底分型','index':i,'price':m['low'],'date':m['date']})
    return fx

def filter_fenxing(fx):
    if len(fx)<2: return fx
    filtered=[fx[0]]
    for i in range(1,len(fx)):
        prev,curr=filtered[-1],fx[i]
        if prev['type']==curr['type']:
            if curr['type']=='顶分型' and curr['price']>prev['price']: filtered[-1]=curr
            elif curr['type']=='底分型' and curr['price']<prev['price']: filtered[-1]=curr
        else: filtered.append(curr)
    return filtered

def build_bi(fx, klines):
    bi=[]
    if len(fx)<2: return bi
    start=fx[0]
    for i in range(1,len(fx)):
        end=fx[i]
        if start['type']!=end['type'] and end['index']-start['index']>=4:
            bi.append({'type':'向上笔' if start['type']=='底分型' else '向下笔','start_idx':start['index'],'end_idx':end['index'],'start_price':start['price'],'end_price':end['price'],'start_date':start['date'],'end_date':end['date']})
            start=end
    return bi

def find_zhongshu(bi):
    if len(bi)<3: return []
    zs=[]
    for i in range(len(bi)-2):
        d1,d2,d3=bi[i],bi[i+1],bi[i+2]
        prices=[d1['start_price'],d1['end_price'],d2['start_price'],d2['end_price'],d3['start_price'],d3['end_price']]
        zg,zd=min(prices),max(prices)
        if zg>zd: zs.append({'zg':zg,'zd':zd,'center':(zg+zd)/2,'bi_start':d1,'bi_end':d3,'strength':'强' if (zg-zd)/zd>0.04 else '中'})
    if len(zs)<=1: return zs
    merged=[zs[0]]
    for i in range(1,len(zs)):
        prev,curr=merged[-1],zs[i]
        if curr['zd']<=prev['zg'] and curr['zg']>=prev['zd']: merged[-1]={'zg':max(prev['zg'],curr['zg']),'zd':min(prev['zd'],curr['zd']),'center':(prev['center']+curr['center'])/2,'bi_start':prev['bi_start'],'bi_end':curr['bi_end'],'strength':prev['strength']}
        else: merged.append(curr)
    return merged

def find_buy_sell_points(bi, zhongshu):
    points=[]
    for i in range(1,len(bi)):
        b=bi[i]
        
        # 一买：向下笔结束，且价格在中枢下方
        if b['type']=='向下笔' and i<len(bi)-1 and bi[i+1]['type']=='向上笔':
            near_zs=next((z for z in zhongshu if b['end_price']<z['zd']),None)
            if near_zs:
                # 检查是否背驰
                prev_down=[bb for bb in bi[:i] if bb['type']=='向下笔']
                if len(prev_down)>=2:
                    prev_len=abs(prev_down[-2]['end_price']-prev_down[-2]['start_price'])
                    curr_len=abs(b['end_price']-b['start_price'])
                    if curr_len<prev_len*0.7:
                        points.append({'type':'一买(背驰)','date':b['end_date'],'price':b['end_price'],
                                      'desc':'中枢下方+下跌力度衰竭，一买信号（背驰确认）','direction':'buy','strength':'强'})
                    else:
                        points.append({'type':'一买','date':b['end_date'],'price':b['end_price'],
                                      'desc':'中枢下方底分型，一买信号','direction':'buy','strength':'中'})
                else:
                    points.append({'type':'一买','date':b['end_date'],'price':b['end_price'],
                                  'desc':'中枢下方底分型，一买信号','direction':'buy','strength':'中'})
            else:
                # 没有中枢，但可能背驰
                prev_down=[bb for bb in bi[:i] if bb['type']=='向下笔']
                if len(prev_down)>=2:
                    prev_len=abs(prev_down[-2]['end_price']-prev_down[-2]['start_price'])
                    curr_len=abs(b['end_price']-b['start_price'])
                    if curr_len<prev_len*0.65:
                        points.append({'type':'一买(纯背驰)','date':b['end_date'],'price':b['end_price'],
                                      'desc':'下跌力度明显衰竭，一买信号（纯背驰）','direction':'buy','strength':'中'})
        
        # 一卖：向上笔结束，且价格在中枢上方
        if b['type']=='向上笔' and i<len(bi)-1 and bi[i+1]['type']=='向下笔':
            near_zs=next((z for z in zhongshu if b['end_price']>z['zg']),None)
            if near_zs:
                prev_up=[bb for bb in bi[:i] if bb['type']=='向上笔']
                if len(prev_up)>=2:
                    prev_len=abs(prev_up[-2]['end_price']-prev_up[-2]['start_price'])
                    curr_len=abs(b['end_price']-b['start_price'])
                    if curr_len<prev_len*0.7:
                        points.append({'type':'一卖(背驰)','date':b['end_date'],'price':b['end_price'],
                                      'desc':'中枢上方+上涨力度衰竭，一卖信号（背驰确认）','direction':'sell','strength':'强'})
                    else:
                        points.append({'type':'一卖','date':b['end_date'],'price':b['end_price'],
                                      'desc':'中枢上方顶分型，一卖信号','direction':'sell','strength':'中'})
                else:
                    points.append({'type':'一卖','date':b['end_date'],'price':b['end_price'],
                                  'desc':'中枢上方顶分型，一卖信号','direction':'sell','strength':'中'})
        
        # 二买：向下笔回踩中枢不破
        if b['type']=='向下笔' and zhongshu:
            last_zs=zhongshu[-1]
            if last_zs['zd']<=b['end_price']<=last_zs['zg']:
                # 检查是否在回调中形成底分型
                if i<len(bi)-1 and bi[i+1]['type']=='向上笔':
                    points.append({'type':'二买','date':b['end_date'],'price':b['end_price'],
                                  'desc':'回踩中枢不破，形成二买','direction':'buy','strength':'中'})
        
        # 二卖：向上笔反弹不过中枢
        if b['type']=='向上笔' and zhongshu:
            last_zs=zhongshu[-1]
            if last_zs['zd']<=b['end_price']<=last_zs['zg']:
                if i<len(bi)-1 and bi[i+1]['type']=='向下笔':
                    points.append({'type':'二卖','date':b['end_date'],'price':b['end_price'],
                                  'desc':'反弹不过中枢，形成二卖','direction':'sell','strength':'中'})
        
        # 三买：向上笔突破中枢后回踩不破
        if b['type']=='向上笔' and zhongshu and i>=2:
            last_zs=zhongshu[-1]
            if b['start_price']>last_zs['zg'] and b['end_price']>last_zs['zg']:
                # 检查前一笔是否向下回踩
                if bi[i-1]['type']=='向下笔' and bi[i-1]['end_price']>last_zs['zg']:
                    points.append({'type':'三买','date':b['start_date'],'price':b['start_price'],
                                  'desc':'突破中枢后回踩不破，三买确认','direction':'buy','strength':'强'})
        
        # 三卖：向下笔跌破中枢后反弹不过
        if b['type']=='向下笔' and zhongshu and i>=2:
            last_zs=zhongshu[-1]
            if b['start_price']<last_zs['zd'] and b['end_price']<last_zs['zd']:
                if bi[i-1]['type']=='向上笔' and bi[i-1]['end_price']<last_zs['zd']:
                    points.append({'type':'三卖','date':b['start_date'],'price':b['start_price'],
                                  'desc':'跌破中枢后反弹不过，三卖确认','direction':'sell','strength':'强'})
    
    return points

def detect_beichi(bi):
    signals=[]
    for i in range(2,len(bi)):
        prev,curr=bi[i-2],bi[i]
        if prev['type']==curr['type']:
            ps=abs(prev['end_price']-prev['start_price'])
            cs=abs(curr['end_price']-curr['start_price'])
            if cs<ps*0.65: signals.append({'type':'顶背驰' if curr['type']=='向上笔' else '底背驰','date':curr['end_date'],'price':curr['end_price'],'desc':f'力度衰减，{"上涨乏力" if curr["type"]=="向上笔" else "下跌衰竭"}'})
    return signals

def analyze_klines(klines):
    merged=merge_klines(klines)
    fx=find_fenxing(merged)
    filtered_fx=filter_fenxing(fx)
    bi=build_bi(filtered_fx,merged)
    zhongshu=find_zhongshu(bi)
    points=find_buy_sell_points(bi,zhongshu)
    beichi=detect_beichi(bi)
    return {'kline_count':len(klines),'fx_count':len(filtered_fx),'bi_count':len(bi),'zhongshu_count':len(zhongshu),'buy_sell_points':points,'beichi_signals':beichi,'bi':bi,'zhongshu':zhongshu}

# ==================== 绘制K线图 ====================

def plot_klines(klines, analysis, code, output_path):
    if not klines: return None
    dates=[k['date'] for k in klines]
    opens=[k['open'] for k in klines]
    highs=[k['high'] for k in klines]
    lows=[k['low'] for k in klines]
    closes=[k['close'] for k in klines]
    price_range=max(highs)-min(lows)

    fig,ax=plt.subplots(figsize=(14,7),facecolor='#0d1117')
    ax.set_facecolor('#0d1117')

    # 绘制K线
    for i in range(len(klines)):
        color='#f85149' if closes[i]>=opens[i] else '#3fb950'
        ax.plot([i,i],[lows[i],highs[i]],color=color,linewidth=1.5)
        body_t=max(opens[i],closes[i]); body_b=min(opens[i],closes[i]); body_h=body_t-body_b
        if body_h>0:
            rect=patches.Rectangle((i-0.3,body_b),0.6,body_h,facecolor=color,edgecolor=color,linewidth=1.5)
            ax.add_patch(rect)
        else: ax.plot([i-0.25,i+0.25],[opens[i],opens[i]],color=color,linewidth=2)

    # 绘制中枢 - 更精准
    for zs in analysis.get('zhongshu',[]):
        si=next((i for i,k in enumerate(klines) if k['date']==zs['bi_start']['start_date']),-1)
        ei=next((i for i,k in enumerate(klines) if k['date']==zs['bi_end']['end_date']),-1)
        if si>=0 and ei>=0:
            # 中枢矩形
            rect=patches.Rectangle((si-0.5,zs['zd']),(ei-si+1),(zs['zg']-zs['zd']),
                                  facecolor=(88/255,166/255,255/255,0.15),edgecolor='#58a6ff',
                                  linewidth=1.8,linestyle='-',alpha=0.7)
            ax.add_patch(rect)
            # 中枢标注
            ax.text(si-1.5,zs['zg']+price_range*0.005,f"ZG:{zs['zg']:.2f}",color='#58a6ff',
                   fontsize=9,ha='right',fontweight='bold')
            ax.text(si-1.5,zs['zd']+price_range*0.005,f"ZD:{zs['zd']:.2f}",color='#58a6ff',
                   fontsize=9,ha='right',fontweight='bold')
            # 中枢中心线
            ax.plot([si-0.5,ei+0.5],[(zs['zg']+zs['zd'])/2,(zs['zg']+zs['zd'])/2],
                   color='#58a6ff',linewidth=0.8,linestyle=':',alpha=0.5)

    # 绘制笔 - 更精准
    for b in analysis.get('bi',[])[-12:]:
        si=next((i for i,k in enumerate(klines) if k['date']==b['start_date']),-1)
        ei=next((i for i,k in enumerate(klines) if k['date']==b['end_date']),-1)
        if si>=0 and ei>=0:
            color='#f85149' if b['type']=='向上笔' else '#3fb950'
            # 笔线
            ax.plot([si,ei],[b['start_price'],b['end_price']],color=color,linewidth=2.8,alpha=0.8)
            # 笔标注
            label_x=si+(ei-si)/2
            label_y=b['start_price']+(b['end_price']-b['start_price'])/2
            ax.text(label_x,label_y+price_range*0.008,f"{'↑' if b['type']=='向上笔' else '↓'}{abs(b['end_price']-b['start_price']):.2f}",
                   color=color,fontsize=8,ha='center',fontweight='bold',
                   bbox=dict(boxstyle='round,pad=0.2',facecolor='black',alpha=0.6))

    # 绘制买卖点 - 更精准
    for pt in analysis.get('buy_sell_points',[])[-10:]:
        idx=next((i for i,k in enumerate(klines) if k['date']==pt['date']),-1)
        if idx>=0:
            color='#ff4444' if pt['direction']=='buy' else '#00cc44'
            marker='^' if pt['direction']=='buy' else 'v'
            size=180 if pt['type'].startswith('一') else 140  # 一买一卖更大
            
            # 点
            ax.scatter(idx,pt['price'],s=size,color=color,edgecolor='white',
                      linewidth=2.5,zorder=20,marker=marker)
            
            # 标注文字 - 更详细
            offset_y=price_range*0.03 if pt['direction']=='buy' else -price_range*0.03
            label=f"{'买' if pt['direction']=='buy' else '卖'}{pt['type'][0]}"  # 买一/卖一
            ax.text(idx,pt['price']+offset_y,label,color='white',fontsize=11,
                   fontweight='bold',ha='center',va='center' if pt['direction']=='buy' else 'center',
                   bbox=dict(boxstyle='round,pad=0.3',facecolor=color,alpha=0.9))

    # 绘制背驰信号
    for bc in analysis.get('beichi_signals',[])[-6:]:
        idx=next((i for i,k in enumerate(klines) if k['date']==bc['date']),-1)
        if idx>=0:
            ax.text(idx,bc['price']+price_range*0.05,f"⚡{bc['type']}",color='#ff9900',
                   fontsize=10,fontweight='bold',ha='center',
                   bbox=dict(boxstyle='round,pad=0.3',facecolor='black',alpha=0.8))

    # 当前价格线
    last_close=closes[-1]
    ax.axhline(y=last_close,color='#8b949e',linewidth=1,linestyle='--',alpha=0.4)
    ax.text(len(klines)-0.5,last_close+price_range*0.01,f"当前:{last_close:.2f}",
           color='#e6edf3',fontsize=9,ha='right',va='bottom')

    ax.set_xlim(-1,len(klines))
    ax.set_ylim(min(lows)*0.98,max(highs)*1.02)
    ax.tick_params(colors='#8b949e',labelsize=10)
    for spine in ax.spines.values(): spine.set_color('#30363d')
    if len(klines)>20:
        step=len(klines)//8; ax.set_xticks(range(0,len(klines),step))
        ax.set_xticklabels([dates[i] for i in range(0,len(klines),step)],rotation=45,ha='right')
    ax.set_title(f"{code} 缠论分析 | 标注精准版",color='#e6edf3',fontsize=14,pad=16)
    ax.grid(True,alpha=0.1,color='#30363d')
    plt.tight_layout()
    plt.savefig(output_path,dpi=130,facecolor='#0d1117')
    plt.close()
    return output_path


# ==================== HTTP服务 ====================

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path=urlparse(self.path).path
        if path=='/' or path=='/index.html':
            self.serve_file('index.html','text/html')
        elif path=='/style.css':
            self.serve_file('style.css','text/css')
        elif path=='/app.js':
            self.serve_file('app.js','application/javascript')
        elif path=='/api/analyze':
            self.handle_analyze()
        elif path=='/api/chart':
            self.handle_chart()
        elif path.startswith('/charts/'):
            self.serve_chart(path)
        else:
            self.send_error(404)

    def do_POST(self):
        if urlparse(self.path).path=='/api/analyze':
            self.handle_analyze()
        else:
            self.send_error(404)

    def serve_file(self, filename, content_type):
        filepath=os.path.join(SCRIPT_DIR,filename)
        if not os.path.exists(filepath):
            self.send_error(404)
            return
        with open(filepath,'rb') as f:
            content=f.read()
        self.send_response(200)
        self.send_header('Content-Type',f'{content_type}; charset=utf-8')
        self.send_header('Content-Length',len(content))
        if filename.endswith('.css') or filename.endswith('.js'):
            self.send_header('Cache-Control','public, max-age=3600')
        self.end_headers()
        self.wfile.write(content)

    def serve_chart(self, path):
        filename=os.path.basename(path)
        filepath=os.path.join(SCRIPT_DIR,'charts',filename)
        if not os.path.exists(filepath):
            self.send_error(404)
            return
        with open(filepath,'rb') as f:
            content=f.read()
        self.send_response(200)
        self.send_header('Content-Type','image/png')
        self.send_header('Content-Length',len(content))
        self.send_header('Cache-Control','public, max-age=86400')
        self.end_headers()
        self.wfile.write(content)

    def handle_analyze(self):
        # 解析参数
        if self.command=='GET':
            qs=parse_qs(urlparse(self.path).query)
            code=qs.get('code',[''])[0]
        else:
            length=int(self.headers.get('Content-Length',0))
            body=self.rfile.read(length).decode()
            try:
                data=json.loads(body)
                code=data.get('code','')
            except:
                code=parse_qs(body).get('code',[''])[0]

        if not code:
            self.send_json({'error':'请输入股票代码'},400)
            return

        code=code.strip().upper()
        # 去掉可能的后缀
        for suffix in ['.SZ','.SH','.BJ']:
            if code.endswith(suffix):
                code=code[:-3]

        if not code.isdigit() or len(code)!=6:
            self.send_json({'error':'股票代码应为6位数字'},400)
            return

        # 确定baostock符号
        if code.startswith('6'): symbol=code+'.SH'
        elif code.startswith(('0','3')): symbol=code+'.SZ'
        else: symbol=code+'.SZ'

        try:
            # 获取数据
            lg=bs.login()
            if lg.error_code!='0':
                self.send_json({'error':'数据服务登录失败'},500)
                return

            end_date=datetime.now().strftime('%Y-%m-%d')
            start_date=(datetime.now()-timedelta(days=365)).strftime('%Y-%m-%d')

            rs=bs.query_history_k_data_plus(symbol,"date,open,high,low,close,volume",start_date=start_date,end_date=end_date,frequency="d",adjustflag="3")
            if rs.error_code!='0':
                bs.logout()
                self.send_json({'error':f'查询失败: {rs.error_msg}'},500)
                return

            rows=[]
            while rs.next(): rows.append(rs.get_row_data())
            bs.logout()

            if not rows:
                self.send_json({'error':'未获取到数据，请检查股票代码'},404)
                return

            klines=[]
            for r in rows:
                try:
                    klines.append({'date':r[0],'open':float(r[1]),'high':float(r[2]),'low':float(r[3]),'close':float(r[4]),'volume':float(r[5])})
                except: continue

            if not klines:
                self.send_json({'error':'数据解析失败'},500)
                return

            # 缠论分析
            analysis=analyze_klines(klines)

            # 生成图表（最近120根K线）
            display_klines=klines[-120:]
            os.makedirs(os.path.join(SCRIPT_DIR,'charts'),exist_ok=True)
            chart_filename=f"{code}_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
            chart_path=os.path.join(SCRIPT_DIR,'charts',chart_filename)
            plot_klines(display_klines,analysis,code,chart_path)

            # 生成报告
            recent=klines[-60:]
            first=recent[0]; last=recent[-1]
            change_pct=((last['close']-first['close'])/first['close']*100)

            # 买卖信号统计
            recent_buys=len([p for p in analysis.get('buy_sell_points',[]) if p['direction']=='buy'])
            recent_sells=len([p for p in analysis.get('buy_sell_points',[]) if p['direction']=='sell'])

            # 白话报告
            plain=f"📊 【{code} 大白话分析报告】\n\n"
            plain+=f"一、整体走势（{first['date']} → {last['date']}，{len(recent)}个交易日）\n"
            plain+=f"近60天，从{first['close']:.2f}走到了{last['close']:.2f}，"
            if change_pct>=0:
                plain+=f"涨了{change_pct:.1f}%。趋势偏多，最近这波走得还不错。\n"
            else:
                plain+=f"跌了{abs(change_pct):.1f}%。趋势偏空，最近行情不太给力。\n"

            # 价格区间分析
            plain+=f"\n期间最高价：{max(k['high'] for k in recent):.2f}，最低价：{min(k['low'] for k in recent):.2f}，"
            plain+=f"振幅{(max(k['high'] for k in recent)-min(k['low'] for k in recent))/min(k['low'] for k in recent)*100:.1f}%。\n"

            # 中枢分析
            plain+="\n二、中枢分析（价格震荡区间）\n"
            if analysis.get('zhongshu'):
                zs=analysis['zhongshu'][-1]
                plain+=f"最近形成了一个震荡中枢，区间为 {zs['zd']:.2f} ~ {zs['zg']:.2f}，"
                if last['close']>zs['zg']:
                    plain+=f"当前价格 {last['close']:.2f} 站在中枢上方，说明多头力量占优。\n"
                    plain+=f"通俗讲：价格冲破了之前的震荡区，买盘比卖盘强。如果回调不破{zs['zg']:.2f}，就是不错的加仓机会（这叫「三买」）。\n"
                elif last['close']<zs['zd']:
                    plain+=f"当前价格 {last['close']:.2f} 跌到了中枢下方，说明空头控盘，抛压较重。\n"
                    plain+=f"通俗讲：价格跌穿了支撑位，卖盘主导。如果能在下方止跌并回到{zs['zd']:.2f}以上，才算企稳信号。\n"
                else:
                    plain+=f"当前价格 {last['close']:.2f} 仍在中枢内震荡，方向不明确。\n"
                    plain+=f"通俗讲：价格在一个箱体里上下晃，还没选方向。突破向上就追，跌破向下就先跑。\n"
                if len(analysis.get('zhongshu',[]))>=2:
                    plain+=f"另外前面还有{len(analysis['zhongshu'])-1}个中枢，整个走势层级比较完整。\n"
            else:
                plain+="暂时还没形成明显的震荡中枢，K线数量积累不够，趋势还在酝酿中。等更多数据出来再看会更清晰。\n"

            # 笔的分析
            plain+="\n三、笔的走势（缠论的核心构件）\n"
            if analysis.get('bi'):
                up_count=sum(1 for b in analysis['bi'][-10:] if b['type']=='向上笔')
                down_count=sum(1 for b in analysis['bi'][-10:] if b['type']=='向下笔')
                plain+=f"最近10笔中，向上笔{up_count}个、向下笔{down_count}个。"
                if up_count>down_count:
                    plain+="向上笔占多数，说明短期趋势偏多，多方力量更强。\n"
                else:
                    plain+="向下笔偏多，说明空方略占上风，短期抛压不小。\n"
                # 最新笔
                last_bi=analysis['bi'][-1]
                plain+=f"最新一笔是「{last_bi['type']}」：{last_bi['start_date']} {last_bi['start_price']:.2f} → {last_bi['end_date']} {last_bi['end_price']:.2f}，"
                if last_bi['type']=='向上笔':
                    plain+=f"涨了{abs(last_bi['end_price']-last_bi['start_price']):.2f}。这波反弹力度需要和前一笔下跌对比，看是否背驰。\n"
                else:
                    plain+=f"跌了{abs(last_bi['end_price']-last_bi['start_price']):.2f}。这波下跌是否衰竭，是判断能不能抄底的关键。\n"

            # 买卖点详解
            plain+="\n四、买卖点详解（这是最核心的决策依据）\n"
            if analysis.get('buy_sell_points'):
                points=analysis['buy_sell_points'][-8:]
                # 按日期排序展示
                for pt in points:
                    if pt['direction']=='buy':
                        if pt['type'].startswith('一买'):
                            plain+=f"\n🔴 【一买 — {pt['date']}】价格 {pt['price']:.2f}\n"
                            plain+="这是缠论里最重要的买点！价格跌到一个震荡中枢的下方，然后止跌反弹，"
                            plain+="说明空方力量衰竭，多方开始反击。这是最安全的抄底位置。\n"
                            plain+="口诀：下跌到中枢下方 → 止跌 → 反弹 → 一买确认。\n"
                        elif pt['type'].startswith('二买'):
                            plain+=f"\n🟡 【二买 — {pt['date']}】价格 {pt['price']:.2f}\n"
                            plain+="一买反弹后，价格回踩中枢不破，形成二次确认。相比一买，二买位置更高但确定性更强。\n"
                            plain+="这是加仓的好位置，止损放在中枢下方即可。\n"
                        elif pt['type']=='三买':
                            plain+=f"\n🟢 【三买 — {pt['date']}】价格 {pt['price']:.2f}\n"
                            plain+="价格突破中枢后回踩，没有跌回中枢内，形成三买。这是趋势加速的确认信号。\n"
                        else:
                            plain+=f"\n🟠 【{pt['type']} — {pt['date']}】价格 {pt['price']:.2f}\n"
                            plain+=f"{pt['desc']}\n"
                    else:
                        if pt['type'].startswith('一卖'):
                            plain+=f"\n🟢 【一卖 — {pt['date']}】价格 {pt['price']:.2f}\n"
                            plain+="这是缠论里最重要的卖点！价格上涨到中枢上方，然后遇阻回调，"
                            plain+="说明多方力量衰竭，空方开始反击。这是减仓或清仓的信号。\n"
                            plain+="口诀：上涨到中枢上方 → 遇阻 → 回调 → 一卖确认。\n"
                        elif pt['type'].startswith('二卖'):
                            plain+=f"\n🟡 【二卖 — {pt['date']}】价格 {pt['price']:.2f}\n"
                            plain+="一卖回落后反弹，没新高就又跌回来，形成二卖。这是最后的逃命机会。\n"
                        else:
                            plain+=f"\n🔵 【{pt['type']} — {pt['date']}】价格 {pt['price']:.2f}\n"
                            plain+=f"{pt['desc']}\n"
            else:
                plain+="目前没有明显的缠论买卖信号。要么走势还没形成，要么信号还需等确认。\n"

            # 背驰
            if analysis.get('beichi_signals'):
                plain+="\n五、背驰信号（力度衰竭预警）\n"
                for bc in analysis['beichi_signals'][-4:]:
                    plain+=f"⚡ {bc['date']} {bc['desc']}\n"
                plain+="背驰的意思是：走势的方向没变，但力量减弱了。就像跑步，还在往前跑但速度慢了，随时可能转向。\n"

            # 总结建议
            plain+="\n六、一句话总结\n"
            summary_parts=[]
            if analysis.get('buy_sell_points'):
                last_pt=analysis['buy_sell_points'][-1]
                if last_pt['direction']=='buy':
                    summary_parts.append(f"最新信号是{last_pt['date']}的{last_pt['type']}（价格{last_pt['price']:.2f}），偏多")
                else:
                    summary_parts.append(f"最新信号是{last_pt['date']}的{last_pt['type']}（价格{last_pt['price']:.2f}），偏空")
            if analysis.get('beichi_signals'):
                summary_parts.append(f"同时有{analysis['beichi_signals'][-1]['type']}")
            if analysis.get('zhongshu'):
                zs=analysis['zhongshu'][-1]
                if last['close']>zs['zg']: summary_parts.append("价格站上中枢")
                elif last['close']<zs['zd']: summary_parts.append("价格跌破中枢")
            if change_pct>=10: summary_parts.append(f"近60天大涨{change_pct:.1f}%")
            elif change_pct<=-10: summary_parts.append(f"近60天大跌{abs(change_pct):.1f}%")
            plain+=("，".join(summary_parts))+"。\n"

            plain+="\n七、操作建议\n"
            if recent_buys>recent_sells:
                plain+="买点多于卖点，整体偏向多头。可以考虑逐步建仓，但不要一次满仓——"
                plain+="建议分批买入，留些子弹应对回调。止损可以放在最近一个中枢下方。\n"
            elif recent_sells>recent_buys:
                plain+="卖点多于卖点，整体偏向空头。如果持有的话，建议逢高减仓。空仓的就别急着进，"
                plain+="等出现明确的买点信号再动手。套牢的就设好止损，别硬扛。\n"
            else:
                plain+="买卖信号数量相当，方向不明确。这种横盘震荡最适合观望。等它自己选出方向再跟，"
                plain+="别在震荡里来回折腾。\n"

            # 技术报告
            tech=f"【{code} 缠论技术分析】\n"
            tech+=f"区间：{first['date']} → {last['date']} | {len(recent)}根K线 | {change_pct:+.2f}%\n"
            tech+=f"分型：{analysis['fx_count']} | 笔：{analysis['bi_count']} | 中枢：{analysis.get('zhongshu_count',0)}\n"
            if analysis.get('zhongshu'):
                zs=analysis['zhongshu'][-1]
                tech+=f"最近中枢：{zs['zg']:.2f}-{zs['zd']:.2f} | 强度：{zs['strength']}\n"

            result={
                'code':code,
                'dateRange':f"{first['date']} → {last['date']}",
                'klineCount':len(recent),
                'changePct':f"{change_pct:+.2f}%",
                'chartUrl':f"/charts/{chart_filename}",
                'plainReport':plain,
                'techReport':tech,
                'fxCount':analysis['fx_count'],
                'biCount':analysis['bi_count'],
                'zhongshuCount':analysis.get('zhongshu_count',0),
                'points':analysis.get('buy_sell_points',[])[-5:],
                'advice':'buy' if recent_buys>recent_sells else ('sell' if recent_sells>recent_buys else 'hold')
            }

            self.send_json(result)

        except Exception as e:
            self.send_json({'error':f'分析出错: {str(e)}'},500)

    def send_json(self, data, status=200):
        body=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',len(body))
        self.send_header('Access-Control-Allow-Origin','*')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args): pass

def main():
    port=8888
    server=HTTPServer(('0.0.0.0',port),Handler)
    print(f'\n{"="*50}')
    print(f'  缠论分析服务已启动')
    print(f'  访问: http://localhost:{port}')
    print(f'  按 Ctrl+C 停止服务')
    print(f'{"="*50}\n')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n服务已停止')
        server.shutdown()

if __name__=='__main__':
    main()