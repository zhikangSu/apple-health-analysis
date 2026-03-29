#!/usr/bin/env python3
"""
Apple Health Export 一键分析工具
================================
使用方法：
  1. 从 iPhone「健康」App 导出数据（设置 > 健康 > 导出所有健康数据）
  2. 解压 zip，得到 apple_health_export 文件夹
  3. 把本脚本放入该文件夹（与「导出.xml」或「export.xml」同级）
  4. 运行: python apple_health_analyzer.py
  5. 产出：
     - health_data.json        完整解析数据（可供程序进一步处理）
     - health_summary.txt      结构化分析摘要（可直接喂给任意 AI 分析）
     - dashboard.html          交互式可视化网页（浏览器打开）

无需安装任何第三方库，纯 Python 标准库。
"""

import xml.sax
import json
import sys
import os
from collections import defaultdict, Counter
from datetime import datetime, timedelta
from pathlib import Path

# ============================================================
# Part 1: SAX Parser — 高效解析百万行级 XML
# ============================================================

class HealthHandler(xml.sax.ContentHandler):
    def __init__(self):
        super().__init__()
        self.daily_steps = defaultdict(float)
        self.daily_distance = defaultdict(float)
        self.daily_active_cal = defaultdict(float)
        self.daily_basal_cal = defaultdict(float)
        self.daily_flights = defaultdict(float)
        self.heart_rates = defaultdict(list)
        self.resting_hr = {}
        self.walking_hr_avg = {}
        self.hrv = defaultdict(list)
        self.spo2 = defaultdict(list)
        self.resp_rate = defaultdict(list)
        self.sleep_records = []
        self.body_mass = []
        self.body_fat = []
        self.bmi = []
        self.height = []
        self.vo2max = []
        self.wrist_temp = []
        self.daily_exercise_min = defaultdict(float)
        self.daily_stand_min = defaultdict(float)
        self.walking_steadiness = []
        self.daily_daylight_min = defaultdict(float)
        self.daily_audio_exposure = defaultdict(list)
        self.workouts = []
        self.activity_summaries = []
        self.me = {}
        self.export_date = ""
        self.six_min_walk = []
        self._count = 0

    def startElement(self, name, attrs):
        self._count += 1
        if self._count % 500000 == 0:
            print(f"  已处理 {self._count} 个元素...", file=sys.stderr)

        if name == "ExportDate":
            self.export_date = attrs.get("value", "")
        elif name == "Me":
            self.me = {
                "dob": attrs.get("HKCharacteristicTypeIdentifierDateOfBirth", ""),
                "sex": attrs.get("HKCharacteristicTypeIdentifierBiologicalSex", ""),
                "blood_type": attrs.get("HKCharacteristicTypeIdentifierBloodType", ""),
            }
        elif name == "Record":
            self._handle_record(attrs)
        elif name == "Workout":
            self._handle_workout(attrs)
        elif name == "ActivitySummary":
            self._handle_activity(attrs)

    def _handle_record(self, attrs):
        rtype = attrs.get("type", "")
        value = attrs.get("value", "")
        start = attrs.get("startDate", "")
        source = attrs.get("sourceName", "")

        if not start or not value:
            if rtype == "HKCategoryTypeIdentifierSleepAnalysis":
                self.sleep_records.append({
                    "start": attrs.get("startDate", ""),
                    "end": attrs.get("endDate", ""),
                    "value": attrs.get("value", ""),
                    "source": source,
                })
            return

        date = start[:10]
        try:
            val = float(value)
        except (ValueError, TypeError):
            if rtype == "HKCategoryTypeIdentifierSleepAnalysis":
                self.sleep_records.append({
                    "start": attrs.get("startDate", ""),
                    "end": attrs.get("endDate", ""),
                    "value": value,
                    "source": source,
                })
            return

        dispatch = {
            "HKQuantityTypeIdentifierStepCount": lambda: self.daily_steps.__setitem__(date, self.daily_steps[date] + val),
            "HKQuantityTypeIdentifierDistanceWalkingRunning": lambda: self.daily_distance.__setitem__(date, self.daily_distance[date] + val),
            "HKQuantityTypeIdentifierActiveEnergyBurned": lambda: self.daily_active_cal.__setitem__(date, self.daily_active_cal[date] + val),
            "HKQuantityTypeIdentifierBasalEnergyBurned": lambda: self.daily_basal_cal.__setitem__(date, self.daily_basal_cal[date] + val),
            "HKQuantityTypeIdentifierFlightsClimbed": lambda: self.daily_flights.__setitem__(date, self.daily_flights[date] + val),
            "HKQuantityTypeIdentifierHeartRate": lambda: self.heart_rates[date].append(val),
            "HKQuantityTypeIdentifierRestingHeartRate": lambda: self.resting_hr.__setitem__(date, val),
            "HKQuantityTypeIdentifierWalkingHeartRateAverage": lambda: self.walking_hr_avg.__setitem__(date, val),
            "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": lambda: self.hrv[date].append(val),
            "HKQuantityTypeIdentifierOxygenSaturation": lambda: self.spo2[date].append(val * 100),
            "HKQuantityTypeIdentifierRespiratoryRate": lambda: self.resp_rate[date].append(val),
            "HKQuantityTypeIdentifierBodyMass": lambda: self.body_mass.append({"date": date, "value": val}),
            "HKQuantityTypeIdentifierBodyFatPercentage": lambda: self.body_fat.append({"date": date, "value": val * 100}),
            "HKQuantityTypeIdentifierBodyMassIndex": lambda: self.bmi.append({"date": date, "value": val}),
            "HKQuantityTypeIdentifierHeight": lambda: self.height.append({"date": date, "value": val}),
            "HKQuantityTypeIdentifierVO2Max": lambda: self.vo2max.append({"date": date, "value": val}),
            "HKQuantityTypeIdentifierAppleSleepingWristTemperature": lambda: self.wrist_temp.append({"date": date, "value": val}),
            "HKQuantityTypeIdentifierAppleExerciseTime": lambda: self.daily_exercise_min.__setitem__(date, self.daily_exercise_min[date] + val),
            "HKQuantityTypeIdentifierAppleStandTime": lambda: self.daily_stand_min.__setitem__(date, self.daily_stand_min[date] + val),
            "HKQuantityTypeIdentifierAppleWalkingSteadiness": lambda: self.walking_steadiness.append({"date": date, "value": val * 100}),
            "HKQuantityTypeIdentifierTimeInDaylight": lambda: self.daily_daylight_min.__setitem__(date, self.daily_daylight_min[date] + val),
            "HKQuantityTypeIdentifierEnvironmentalAudioExposure": lambda: self.daily_audio_exposure[date].append(val),
            "HKQuantityTypeIdentifierSixMinuteWalkTestDistance": lambda: self.six_min_walk.append({"date": date, "value": val}),
        }
        fn = dispatch.get(rtype)
        if fn:
            fn()

    def _handle_workout(self, attrs):
        w = {
            "type": attrs.get("workoutActivityType", "").replace("HKWorkoutActivityType", ""),
            "duration_min": 0, "distance_km": 0, "calories": 0,
            "start": attrs.get("startDate", ""),
            "end": attrs.get("endDate", ""),
            "source": attrs.get("sourceName", ""),
        }
        try: w["duration_min"] = round(float(attrs.get("duration", 0)), 1)
        except: pass
        try: w["distance_km"] = round(float(attrs.get("totalDistance", 0)), 2)
        except: pass
        try: w["calories"] = round(float(attrs.get("totalEnergyBurned", 0)), 1)
        except: pass
        self.workouts.append(w)

    def _handle_activity(self, attrs):
        s = {"date": attrs.get("dateComponents", ""),
             "active_cal": 0, "active_cal_goal": 0,
             "exercise_min": 0, "exercise_goal": 0,
             "stand_hours": 0, "stand_goal": 0}
        for k, a in [("active_cal","activeEnergyBurned"),("active_cal_goal","activeEnergyBurnedGoal"),
                      ("exercise_min","appleExerciseTime"),("exercise_goal","appleExerciseTimeGoal"),
                      ("stand_hours","appleStandHours"),("stand_goal","appleStandHoursGoal")]:
            try: s[k] = round(float(attrs.get(a, 0)), 1)
            except: pass
        self.activity_summaries.append(s)

    def get_result(self):
        daily_hr = {}
        for date, rates in self.heart_rates.items():
            if rates:
                daily_hr[date] = {"avg": round(sum(rates)/len(rates),1), "min": round(min(rates),1), "max": round(max(rates),1), "count": len(rates)}

        daily_hrv = {d: round(sum(v)/len(v),1) for d,v in self.hrv.items() if v}
        daily_spo2 = {d: {"avg": round(sum(v)/len(v),1), "min": round(min(v),1), "max": round(max(v),1)} for d,v in self.spo2.items() if v}
        daily_resp = {d: round(sum(v)/len(v),1) for d,v in self.resp_rate.items() if v}

        sleep_nights = defaultdict(float)
        sleep_details = defaultdict(lambda: defaultdict(float))
        for rec in self.sleep_records:
            val = rec["value"]
            try:
                start = datetime.strptime(rec["start"][:19], "%Y-%m-%d %H:%M:%S")
                end = datetime.strptime(rec["end"][:19], "%Y-%m-%d %H:%M:%S")
                hours = (end - start).total_seconds() / 3600
            except: continue
            night_date = start.strftime("%Y-%m-%d")
            if "AsleepCore" in val or "Asleep" == val.split("Analysis")[-1]:
                sleep_nights[night_date] += hours; sleep_details[night_date]["core"] += hours
            elif "AsleepDeep" in val:
                sleep_nights[night_date] += hours; sleep_details[night_date]["deep"] += hours
            elif "AsleepREM" in val:
                sleep_nights[night_date] += hours; sleep_details[night_date]["rem"] += hours
            elif "Awake" in val or "InBed" in val:
                sleep_details[night_date]["awake"] += hours

        sleep_data = {}
        for date in sorted(sleep_nights.keys()):
            total = sleep_nights[date]
            if 1 < total < 18:
                sleep_data[date] = {"total": round(total,2), "core": round(sleep_details[date].get("core",0),2),
                                    "deep": round(sleep_details[date].get("deep",0),2), "rem": round(sleep_details[date].get("rem",0),2),
                                    "awake": round(sleep_details[date].get("awake",0),2)}

        daily_audio = {d: round(sum(v)/len(v),1) for d,v in self.daily_audio_exposure.items() if v}

        def to_list(d):
            if not d: return []
            sample = list(d.values())[0]
            if isinstance(sample, dict): return [{"date":k,**v} for k,v in sorted(d.items())]
            return [{"date":k,"value":v} for k,v in sorted(d.items())]

        return {
            "me": self.me, "export_date": self.export_date,
            "daily_steps": to_list(dict(self.daily_steps)),
            "daily_distance": to_list(dict(self.daily_distance)),
            "daily_active_cal": to_list(dict(self.daily_active_cal)),
            "daily_basal_cal": to_list(dict(self.daily_basal_cal)),
            "daily_flights": to_list(dict(self.daily_flights)),
            "daily_hr": [{"date":k,**v} for k,v in sorted(daily_hr.items())],
            "resting_hr": to_list(self.resting_hr),
            "walking_hr_avg": to_list(self.walking_hr_avg),
            "daily_hrv": to_list(daily_hrv),
            "daily_spo2": [{"date":k,**v} for k,v in sorted(daily_spo2.items())],
            "daily_resp": to_list(daily_resp),
            "sleep": [{"date":k,**v} for k,v in sorted(sleep_data.items())],
            "body_mass": self.body_mass, "body_fat": self.body_fat, "bmi": self.bmi, "height": self.height,
            "vo2max": sorted(self.vo2max, key=lambda x: x["date"]),
            "wrist_temp": sorted(self.wrist_temp, key=lambda x: x["date"]),
            "daily_exercise_min": to_list(dict(self.daily_exercise_min)),
            "daily_stand_min": to_list(dict(self.daily_stand_min)),
            "walking_steadiness": sorted(self.walking_steadiness, key=lambda x: x["date"]),
            "daily_daylight_min": to_list(dict(self.daily_daylight_min)),
            "daily_audio_exposure": to_list(daily_audio),
            "six_min_walk": sorted(self.six_min_walk, key=lambda x: x["date"]),
            "workouts": self.workouts,
            "activity_summaries": self.activity_summaries,
        }


# ============================================================
# Part 2: 统计分析 + 文本摘要生成
# ============================================================

def safe_avg(lst):
    return sum(lst) / len(lst) if lst else 0

def safe_pct(count, total):
    return count / total * 100 if total else 0

def compute_age(dob_str):
    if not dob_str: return "未知"
    try:
        dob = datetime.strptime(dob_str, "%Y-%m-%d")
        today = datetime.now()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        return str(age)
    except: return "未知"

def sex_zh(s):
    m = {"HKBiologicalSexMale": "男", "HKBiologicalSexFemale": "女", "HKBiologicalSexOther": "其他"}
    return m.get(s, "未设置")

def generate_summary(data):
    """生成结构化文本摘要，可直接复制给任意AI分析。"""
    lines = []
    L = lines.append

    age = compute_age(data["me"].get("dob",""))
    sex = sex_zh(data["me"].get("sex",""))

    L("=" * 60)
    L("Apple Health 数据分析摘要")
    L("=" * 60)
    L(f"导出日期: {data['export_date']}")
    L(f"出生日期: {data['me'].get('dob','未知')}  性别: {sex}  年龄: {age}岁")
    if data["daily_steps"]:
        L(f"数据跨度: {data['daily_steps'][0]['date']} ~ {data['daily_steps'][-1]['date']}")
    L("")

    # --- Steps ---
    steps = [x["value"] for x in data["daily_steps"]]
    if steps:
        L("## 每日步数")
        L(f"  记录天数: {len(steps)}")
        L(f"  日均: {safe_avg(steps):.0f} 步")
        L(f"  最小: {min(steps):.0f}  最大: {max(steps):.0f}")
        L(f"  < 3000步的天数: {sum(1 for s in steps if s<3000)} ({safe_pct(sum(1 for s in steps if s<3000), len(steps)):.1f}%)")
        L(f"  < 5000步的天数: {sum(1 for s in steps if s<5000)} ({safe_pct(sum(1 for s in steps if s<5000), len(steps)):.1f}%)")
        L(f"  >= 10000步的天数: {sum(1 for s in steps if s>=10000)} ({safe_pct(sum(1 for s in steps if s>=10000), len(steps)):.1f}%)")
        # Monthly trend
        monthly = defaultdict(list)
        for x in data["daily_steps"]:
            monthly[x["date"][:7]].append(x["value"])
        L("  月均趋势:")
        for m in sorted(monthly.keys()):
            L(f"    {m}: {safe_avg(monthly[m]):.0f} 步/天")
        L("")

    # --- Heart Rate ---
    rhr = [x["value"] for x in data["resting_hr"]]
    if rhr:
        L("## 静息心率")
        L(f"  记录天数: {len(rhr)}")
        L(f"  平均: {safe_avg(rhr):.1f} bpm")
        L(f"  范围: {min(rhr):.0f} - {max(rhr):.0f} bpm")
        L(f"  > 80 bpm 天数: {sum(1 for r in rhr if r>80)}")
        L("")

    hr_data = data["daily_hr"]
    if hr_data:
        L("## 全天心率")
        avgs = [x["avg"] for x in hr_data]
        mins = [x["min"] for x in hr_data]
        maxs = [x["max"] for x in hr_data]
        L(f"  日均心率平均: {safe_avg(avgs):.1f} bpm")
        L(f"  日最低心率平均: {safe_avg(mins):.1f} bpm")
        L(f"  日最高心率平均: {safe_avg(maxs):.1f} bpm")
        L("")

    # --- HRV ---
    hrv = [x["value"] for x in data["daily_hrv"]]
    if hrv:
        L("## 心率变异性 (HRV SDNN)")
        L(f"  记录天数: {len(hrv)}")
        L(f"  平均: {safe_avg(hrv):.1f} ms")
        L(f"  范围: {min(hrv):.1f} - {max(hrv):.1f} ms")
        L("")

    # --- SpO2 ---
    if data["daily_spo2"]:
        spo2_avg = [x["avg"] for x in data["daily_spo2"]]
        spo2_min = [x["min"] for x in data["daily_spo2"]]
        L("## 血氧饱和度 (SpO2)")
        L(f"  记录天数: {len(spo2_avg)}")
        L(f"  日均平均: {safe_avg(spo2_avg):.1f}%")
        L(f"  日均最低: {safe_avg(spo2_min):.1f}%")
        L(f"  日均值 < 95% 的天数: {sum(1 for s in spo2_avg if s<95)} ({safe_pct(sum(1 for s in spo2_avg if s<95), len(spo2_avg)):.1f}%)")
        L(f"  日最低值 < 90% 的天数: {sum(1 for s in spo2_min if s<90)} ({safe_pct(sum(1 for s in spo2_min if s<90), len(spo2_min)):.1f}%)")
        L("")

    # --- Sleep ---
    if data["sleep"]:
        sleep_total = [x["total"] for x in data["sleep"]]
        sleep_deep = [x["deep"] for x in data["sleep"] if x.get("deep",0) > 0]
        sleep_rem = [x["rem"] for x in data["sleep"] if x.get("rem",0) > 0]
        L("## 睡眠")
        L(f"  记录夜数: {len(sleep_total)}")
        L(f"  平均总睡眠: {safe_avg(sleep_total):.1f} 小时")
        L(f"  范围: {min(sleep_total):.1f} - {max(sleep_total):.1f} 小时")
        L(f"  < 6小时: {sum(1 for s in sleep_total if s<6)} 夜 ({safe_pct(sum(1 for s in sleep_total if s<6), len(sleep_total)):.1f}%)")
        L(f"  < 7小时: {sum(1 for s in sleep_total if s<7)} 夜 ({safe_pct(sum(1 for s in sleep_total if s<7), len(sleep_total)):.1f}%)")
        L(f"  >= 8小时: {sum(1 for s in sleep_total if s>=8)} 夜 ({safe_pct(sum(1 for s in sleep_total if s>=8), len(sleep_total)):.1f}%)")
        if sleep_deep:
            L(f"  平均深睡: {safe_avg(sleep_deep):.2f} 小时")
        if sleep_rem:
            L(f"  平均REM: {safe_avg(sleep_rem):.2f} 小时")
        # Monthly sleep trend
        monthly_sleep = defaultdict(list)
        for x in data["sleep"]:
            monthly_sleep[x["date"][:7]].append(x["total"])
        L("  月均趋势:")
        for m in sorted(monthly_sleep.keys()):
            L(f"    {m}: {safe_avg(monthly_sleep[m]):.1f}h (n={len(monthly_sleep[m])})")
        L("")

    # --- VO2 Max ---
    vo2 = data["vo2max"]
    if vo2:
        vals = [x["value"] for x in vo2]
        L("## VO2 Max (最大摄氧量)")
        L(f"  测量次数: {len(vals)}")
        L(f"  平均: {safe_avg(vals):.1f} mL/kg/min")
        L(f"  最早: {vo2[0]['date']} = {vo2[0]['value']:.1f}")
        L(f"  最新: {vo2[-1]['date']} = {vo2[-1]['value']:.1f}")
        L(f"  范围: {min(vals):.1f} - {max(vals):.1f}")
        L("")

    # --- Body Mass ---
    if data["body_mass"]:
        L("## 体重")
        for m in data["body_mass"]:
            L(f"  {m['date']}: {m['value']} kg")
        L("")

    if data["body_fat"]:
        L("## 体脂率")
        for m in data["body_fat"]:
            L(f"  {m['date']}: {m['value']:.1f}%")
        L("")

    if data["height"]:
        L("## 身高")
        for m in data["height"]:
            L(f"  {m['date']}: {m['value']} cm")
        L("")

    # --- Exercise ---
    exer = [x["value"] for x in data["daily_exercise_min"]]
    if exer:
        L("## 运动时间")
        L(f"  记录天数: {len(exer)}")
        L(f"  日均: {safe_avg(exer):.1f} 分钟")
        L(f"  < 5分钟天数: {sum(1 for e in exer if e<5)} ({safe_pct(sum(1 for e in exer if e<5), len(exer)):.1f}%)")
        L(f"  >= 30分钟天数: {sum(1 for e in exer if e>=30)} ({safe_pct(sum(1 for e in exer if e>=30), len(exer)):.1f}%)")
        L("")

    # --- Daylight ---
    daylight = [x["value"] for x in data["daily_daylight_min"]]
    if daylight:
        L("## 户外日照时间")
        L(f"  记录天数: {len(daylight)}")
        L(f"  日均: {safe_avg(daylight):.1f} 分钟")
        L(f"  < 30分钟天数: {sum(1 for d in daylight if d<30)} ({safe_pct(sum(1 for d in daylight if d<30), len(daylight)):.1f}%)")
        L("")

    # --- Respiratory ---
    resp = [x["value"] for x in data["daily_resp"]]
    if resp:
        L("## 呼吸频率")
        L(f"  记录天数: {len(resp)}")
        L(f"  平均: {safe_avg(resp):.1f} 次/分")
        L(f"  范围: {min(resp):.1f} - {max(resp):.1f}")
        L("")

    # --- Audio ---
    audio = [x["value"] for x in data["daily_audio_exposure"]]
    if audio:
        L("## 环境音量")
        L(f"  日均: {safe_avg(audio):.1f} dB")
        L(f"  最高日均: {max(audio):.1f} dB")
        L(f"  > 80dB 天数: {sum(1 for a in audio if a>80)}")
        L("")

    # --- Walking Steadiness ---
    ws = [x["value"] for x in data["walking_steadiness"]]
    if ws:
        L("## 步行稳定性")
        L(f"  平均: {safe_avg(ws):.1f}%")
        L(f"  范围: {min(ws):.1f}% - {max(ws):.1f}%")
        L("")

    # --- Wrist Temp ---
    wt = [x["value"] for x in data["wrist_temp"]]
    if wt:
        L("## 腕温偏差")
        L(f"  测量次数: {len(wt)}")
        L(f"  平均: {safe_avg(wt):+.2f} °C")
        L(f"  范围: {min(wt):+.2f} ~ {max(wt):+.2f} °C")
        L("")

    # --- Activity Rings ---
    summaries = data["activity_summaries"]
    if summaries:
        cal_met = sum(1 for s in summaries if s["active_cal"] >= s["active_cal_goal"] and s["active_cal_goal"] > 0)
        L("## 活动目标 (Activity Rings)")
        L(f"  总天数: {len(summaries)}")
        L(f"  活动卡路里目标达成: {cal_met} 天 ({safe_pct(cal_met, len(summaries)):.1f}%)")
        L("")

    # --- Workouts ---
    if data["workouts"]:
        L("## 运动记录")
        L(f"  总次数: {len(data['workouts'])}")
        types = Counter(w["type"] for w in data["workouts"])
        for t, c in types.most_common():
            L(f"  {t}: {c} 次")
        L("")
        L("  详细记录:")
        for w in sorted(data["workouts"], key=lambda x: x["start"], reverse=True):
            dist = f"{w['distance_km']:.1f}km" if w["distance_km"] > 0 else "-"
            cal = f"{w['calories']:.0f}kcal" if w["calories"] > 0 else "-"
            L(f"    {w['start'][:10]} | {w['type']:30s} | {w['duration_min']:.0f}min | {dist} | {cal}")
        L("")

    L("=" * 60)
    L("以上数据由 apple_health_analyzer.py 自动从 Apple Health Export XML 解析生成。")
    L("你可以将此文本直接复制给任意 AI 助手，请求进一步的健康分析和建议。")
    L("=" * 60)

    return "\n".join(lines)


# ============================================================
# Part 3: Dashboard HTML 生成
# ============================================================

def weekly_avg(data, key="value"):
    weeks = defaultdict(list)
    for item in data:
        d = datetime.strptime(item["date"], "%Y-%m-%d")
        week_start = d - timedelta(days=d.weekday())
        weeks[week_start.strftime("%Y-%m-%d")].append(item[key] if isinstance(key, str) else key(item))
    return [{"date": w, "value": round(sum(v)/len(v),1)} for w, v in sorted(weeks.items())]

def monthly_avg(data, key="value"):
    months = defaultdict(list)
    for item in data:
        months[item["date"][:7]].append(item[key] if isinstance(key, str) else key(item))
    return [{"date": m, "value": round(sum(v)/len(v),1)} for m, v in sorted(months.items())]

def build_html(data):
    w_steps = weekly_avg(data["daily_steps"])
    w_rhr = weekly_avg(data["resting_hr"])
    w_hr_min = weekly_avg(data["daily_hr"], key=lambda x: x["min"])
    w_hr_max = weekly_avg(data["daily_hr"], key=lambda x: x["max"])
    w_hr_avg = weekly_avg(data["daily_hr"], key=lambda x: x["avg"])
    w_hrv = weekly_avg(data["daily_hrv"])
    w_spo2_avg = weekly_avg(data["daily_spo2"], key=lambda x: x["avg"]) if data["daily_spo2"] else []
    w_spo2_min = weekly_avg(data["daily_spo2"], key=lambda x: x["min"]) if data["daily_spo2"] else []
    w_sleep = weekly_avg(data["sleep"], key=lambda x: x["total"]) if data["sleep"] else []
    w_deep = weekly_avg(data["sleep"], key=lambda x: x["deep"]) if data["sleep"] else []
    w_rem = weekly_avg(data["sleep"], key=lambda x: x["rem"]) if data["sleep"] else []
    w_core = weekly_avg(data["sleep"], key=lambda x: x["core"]) if data["sleep"] else []
    w_exercise = weekly_avg(data["daily_exercise_min"]) if data["daily_exercise_min"] else []
    w_active_cal = weekly_avg(data["daily_active_cal"]) if data["daily_active_cal"] else []
    w_daylight = weekly_avg(data["daily_daylight_min"]) if data["daily_daylight_min"] else []
    w_resp = weekly_avg(data["daily_resp"]) if data["daily_resp"] else []

    ring_monthly = defaultdict(lambda: {"met":0,"total":0})
    for s in data["activity_summaries"]:
        m = s["date"][:7]
        ring_monthly[m]["total"] += 1
        if s["active_cal"] >= s["active_cal_goal"] and s["active_cal_goal"] > 0:
            ring_monthly[m]["met"] += 1
    ring_data = [{"date":m,"value":round(v["met"]/v["total"]*100,1)} for m,v in sorted(ring_monthly.items()) if v["total"]>0]

    # Stats
    steps_vals = [x["value"] for x in data["daily_steps"]]
    avg_steps = safe_avg(steps_vals)
    low_step_pct = safe_pct(sum(1 for s in steps_vals if s<3000), len(steps_vals))
    sleep_vals = [x["total"] for x in data["sleep"]]
    avg_sleep = safe_avg(sleep_vals)
    short_sleep_pct = safe_pct(sum(1 for s in sleep_vals if s<6), len(sleep_vals))
    rhr_vals = [x["value"] for x in data["resting_hr"]]
    avg_rhr = safe_avg(rhr_vals)
    hrv_vals = [x["value"] for x in data["daily_hrv"]]
    avg_hrv = safe_avg(hrv_vals)
    spo2_avgs = [x["avg"] for x in data["daily_spo2"]]
    avg_spo2 = safe_avg(spo2_avgs)
    low_spo2_pct = safe_pct(sum(1 for s in spo2_avgs if s<95), len(spo2_avgs))
    vo2_vals = [x["value"] for x in data["vo2max"]]
    latest_vo2 = vo2_vals[-1] if vo2_vals else 0
    first_vo2 = vo2_vals[0] if vo2_vals else 0
    daylight_vals = [x["value"] for x in data["daily_daylight_min"]]
    avg_daylight = safe_avg(daylight_vals)
    bm = data["body_mass"]
    age = compute_age(data["me"].get("dob",""))
    sex = sex_zh(data["me"].get("sex",""))

    # Weight trend text
    if len(bm) >= 2:
        weight_text = f"{bm[0]['value']}kg &rarr; {bm[-1]['value']}kg"
    elif len(bm) == 1:
        weight_text = f"{bm[0]['value']}kg"
    else:
        weight_text = "无数据"

    def js(obj):
        return json.dumps(obj, ensure_ascii=False)

    # Build issue cards dynamically
    issue_cards = ""

    if sleep_vals:
        severity = "" if avg_sleep < 6.5 else " warn" if avg_sleep < 7 else " ok"
        stat_cls = "bad" if avg_sleep < 6.5 else "warn" if avg_sleep < 7 else "ok"
        issue_cards += f"""
  <div class="issue-card{severity}">
    <h3>睡眠</h3>
    <div class="stat {stat_cls}">{avg_sleep:.1f}h / 晚</div>
    <p>{short_sleep_pct:.0f}% 的夜晚不足6小时。成年人推荐7-9小时。</p>
  </div>"""

    if steps_vals:
        severity = " warn" if avg_steps < 8000 else " ok"
        stat_cls = "warn" if avg_steps < 5000 else "warn" if avg_steps < 8000 else "ok"
        issue_cards += f"""
  <div class="issue-card{severity}">
    <h3>日均步数</h3>
    <div class="stat {stat_cls}">{avg_steps:.0f} 步/天</div>
    <p>{low_step_pct:.0f}% 的天数不足3000步。建议日均8000-10000步。</p>
  </div>"""

    if len(bm) >= 2:
        delta = bm[-1]["value"] - bm[0]["value"]
        severity = "" if delta > 5 else " warn" if delta > 2 else " ok"
        stat_cls = "bad" if delta > 5 else "warn" if delta > 2 else "ok"
        issue_cards += f"""
  <div class="issue-card{severity}">
    <h3>体重趋势</h3>
    <div class="stat {stat_cls}">{weight_text}</div>
    <p>变化 {delta:+.1f}kg。</p>
  </div>"""

    if spo2_avgs:
        severity = " warn" if low_spo2_pct > 5 else " ok"
        stat_cls = "warn" if low_spo2_pct > 5 else "ok"
        issue_cards += f"""
  <div class="issue-card{severity}">
    <h3>血氧 SpO2</h3>
    <div class="stat {stat_cls}">{avg_spo2:.1f}%</div>
    <p>{low_spo2_pct:.0f}% 的天数日均低于95%。</p>
  </div>"""

    if daylight_vals:
        severity = " warn" if avg_daylight < 60 else " ok"
        stat_cls = "warn" if avg_daylight < 60 else "ok"
        issue_cards += f"""
  <div class="issue-card{severity}">
    <h3>日照时间</h3>
    <div class="stat {stat_cls}">{avg_daylight:.0f} 分钟/天</div>
    <p>推荐每日至少60-120分钟户外光照。</p>
  </div>"""

    if hrv_vals:
        stat_cls = "ok" if avg_hrv >= 30 else "warn"
        issue_cards += f"""
  <div class="issue-card ok">
    <h3>心率变异性 HRV</h3>
    <div class="stat {stat_cls}">{avg_hrv:.0f} ms</div>
    <p>HRV反映自主神经系统平衡。</p>
  </div>"""

    if rhr_vals:
        stat_cls = "ok" if avg_rhr < 80 else "warn"
        issue_cards += f"""
  <div class="issue-card ok">
    <h3>静息心率</h3>
    <div class="stat {stat_cls}">{avg_rhr:.0f} bpm</div>
    <p>正常范围60-100bpm。</p>
  </div>"""

    if vo2_vals:
        stat_cls = "warn" if latest_vo2 < 40 else "ok"
        issue_cards += f"""
  <div class="issue-card{"" if latest_vo2 < 40 else " ok"}">
    <h3>VO2 Max</h3>
    <div class="stat {stat_cls}">{latest_vo2:.1f} mL/kg/min</div>
    <p>最大摄氧量，衡量心肺耐力。</p>
  </div>"""

    # Data span
    date_range = ""
    if data["daily_steps"]:
        date_range = f"{data['daily_steps'][0]['date']} ~ {data['daily_steps'][-1]['date']}"

    # Workout rows
    workout_type_zh = {
        "Walking":"步行","Running":"跑步","Cycling":"骑行","Hiking":"徒步",
        "Badminton":"羽毛球","StairClimbing":"爬楼梯","Swimming":"游泳",
        "FunctionalStrengthTraining":"力量训练","CoreTraining":"核心训练",
        "MixedCardio":"混合有氧","HighIntensityIntervalTraining":"HIIT",
        "Yoga":"瑜伽","Dance":"舞蹈","Elliptical":"椭圆机","Rowing":"划船",
        "TableTennis":"乒乓球","Basketball":"篮球","Soccer":"足球",
    }
    workout_rows = ""
    for w in sorted(data["workouts"], key=lambda x: x["start"], reverse=True):
        t = workout_type_zh.get(w["type"], w["type"])
        dist = f"{w['distance_km']:.1f}km" if w["distance_km"] > 0 else "-"
        cal = f"{w['calories']:.0f}kcal" if w["calories"] > 0 else "-"
        workout_rows += f"      <tr><td>{w['start'][:10]}</td><td>{t}</td><td>{w['duration_min']:.0f}分钟</td><td>{dist}</td><td>{cal}</td></tr>\n"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Apple Health Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-adapter-date-fns@3.0.0/dist/chartjs-adapter-date-fns.bundle.min.js"></script>
<style>
:root {{ --bg:#0d1117;--card:#161b22;--border:#30363d;--text:#e6edf3;--text2:#8b949e;--accent:#58a6ff;--green:#3fb950;--yellow:#d29922;--red:#f85149;--purple:#bc8cff;--pink:#f778ba; }}
* {{ margin:0;padding:0;box-sizing:border-box; }}
body {{ background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;line-height:1.5;padding:20px; }}
.header {{ text-align:center;margin-bottom:30px;padding:30px;background:linear-gradient(135deg,#1a1f2e,#0d1117);border-radius:16px;border:1px solid var(--border); }}
.header h1 {{ font-size:28px;margin-bottom:8px;background:linear-gradient(135deg,var(--accent),var(--purple));-webkit-background-clip:text;-webkit-text-fill-color:transparent; }}
.header .subtitle {{ color:var(--text2);font-size:14px; }}
.header .meta {{ display:flex;justify-content:center;gap:20px;margin-top:16px;flex-wrap:wrap; }}
.header .meta-item {{ background:var(--card);padding:8px 20px;border-radius:8px;border:1px solid var(--border);font-size:13px; }}
.header .meta-item span {{ color:var(--accent);font-weight:600; }}
.issues {{ display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-bottom:30px; }}
.issue-card {{ background:var(--card);border-radius:12px;padding:20px;border-left:4px solid var(--red); }}
.issue-card.warn {{ border-left-color:var(--yellow); }}
.issue-card.ok {{ border-left-color:var(--green); }}
.issue-card h3 {{ font-size:15px;margin-bottom:6px; }}
.issue-card .stat {{ font-size:28px;font-weight:700;margin:8px 0; }}
.issue-card .stat.bad {{ color:var(--red); }}
.issue-card .stat.warn {{ color:var(--yellow); }}
.issue-card .stat.ok {{ color:var(--green); }}
.issue-card p {{ font-size:13px;color:var(--text2);line-height:1.6; }}
.charts {{ display:grid;grid-template-columns:repeat(auto-fit,minmax(480px,1fr));gap:20px;margin-bottom:30px; }}
.chart-card {{ background:var(--card);border-radius:12px;padding:20px;border:1px solid var(--border); }}
.chart-card h3 {{ font-size:15px;margin-bottom:12px;color:var(--text2); }}
.chart-card canvas {{ width:100%!important;max-height:280px; }}
.chart-card.wide {{ grid-column:1/-1; }}
.workout-table {{ width:100%;border-collapse:collapse;font-size:13px; }}
.workout-table th,.workout-table td {{ padding:10px 14px;text-align:left;border-bottom:1px solid var(--border); }}
.workout-table th {{ color:var(--text2);font-weight:500; }}
.workout-table tr:hover {{ background:rgba(88,166,255,0.05); }}
.section-title {{ font-size:20px;margin:30px 0 16px;padding-left:12px;border-left:3px solid var(--accent); }}
@media (max-width:600px) {{ .charts,.issues {{ grid-template-columns:1fr; }} body {{ padding:10px; }} }}
</style>
</head>
<body>
<div class="header">
  <h1>Apple Health Dashboard</h1>
  <div class="subtitle">Apple Watch 健康数据可视化分析</div>
  <div class="meta">
    <div class="meta-item">导出日期 <span>{data['export_date'][:10]}</span></div>
    <div class="meta-item">数据跨度 <span>{date_range}</span></div>
    <div class="meta-item">年龄 <span>{age}岁</span></div>
    <div class="meta-item">性别 <span>{sex}</span></div>
    <div class="meta-item">记录天数 <span>{len(data['daily_steps'])}</span></div>
  </div>
</div>

<h2 class="section-title">健康指标概览</h2>
<div class="issues">{issue_cards}
</div>

<h2 class="section-title">趋势图表</h2>
<div class="charts">
  <div class="chart-card wide"><h3>每周平均步数</h3><canvas id="stepsChart"></canvas></div>
  <div class="chart-card"><h3>静息心率 (周均)</h3><canvas id="rhrChart"></canvas></div>
  <div class="chart-card"><h3>心率范围 (周均)</h3><canvas id="hrRangeChart"></canvas></div>
  <div class="chart-card"><h3>HRV 心率变异性 (周均)</h3><canvas id="hrvChart"></canvas></div>
  <div class="chart-card"><h3>血氧 SpO2 (周均)</h3><canvas id="spo2Chart"></canvas></div>
  <div class="chart-card wide"><h3>每周平均睡眠时长</h3><canvas id="sleepChart"></canvas></div>
  <div class="chart-card"><h3>睡眠分期 (周均)</h3><canvas id="sleepStageChart"></canvas></div>
  <div class="chart-card"><h3>VO2 Max</h3><canvas id="vo2Chart"></canvas></div>
  <div class="chart-card"><h3>每周运动时间</h3><canvas id="exerciseChart"></canvas></div>
  <div class="chart-card"><h3>活动目标达成率 (月)</h3><canvas id="ringChart"></canvas></div>
  <div class="chart-card"><h3>每周活动卡路里</h3><canvas id="calChart"></canvas></div>
  <div class="chart-card"><h3>日照时间 (周均)</h3><canvas id="daylightChart"></canvas></div>
  <div class="chart-card"><h3>呼吸频率 (周均)</h3><canvas id="respChart"></canvas></div>
  <div class="chart-card"><h3>体重变化</h3><canvas id="weightChart"></canvas></div>
</div>

<h2 class="section-title">运动记录</h2>
<div class="chart-card" style="margin-bottom:30px;">
  <table class="workout-table">
    <thead><tr><th>日期</th><th>类型</th><th>时长</th><th>距离</th><th>卡路里</th></tr></thead>
    <tbody>
{workout_rows}    </tbody>
  </table>
</div>

<div style="text-align:center;color:var(--text2);padding:30px;font-size:12px;">
  Generated by apple_health_analyzer.py | Charts by Chart.js
</div>

<script>
Chart.defaults.color='#8b949e';Chart.defaults.borderColor='#30363d';
Chart.defaults.font.family='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif';
Chart.defaults.font.size=11;
Chart.defaults.plugins.legend.labels.boxWidth=14;
Chart.defaults.plugins.legend.labels.boxHeight=14;
Chart.defaults.plugins.legend.labels.padding=16;
Chart.defaults.elements.point.radius=2;
Chart.defaults.elements.point.hoverRadius=6;
Chart.defaults.elements.point.hitRadius=10;
Chart.defaults.elements.line.tension=0.3;
Chart.defaults.elements.line.borderWidth=2;
Chart.defaults.interaction.mode='index';
Chart.defaults.interaction.intersect=false;
Chart.defaults.plugins.tooltip.enabled=true;

const T={{type:'time',time:{{unit:'month',tooltipFormat:'yyyy-MM-dd'}},grid:{{display:false}}}};
function C(id,cfg){{new Chart(document.getElementById(id),cfg);}}

const wSteps={js(w_steps)};
if(wSteps.length) C('stepsChart',{{type:'bar',data:{{labels:wSteps.map(d=>d.date),datasets:[{{label:'周均步数',data:wSteps.map(d=>d.value),backgroundColor:wSteps.map(d=>d.value>=8000?'#3fb950':d.value>=5000?'#d29922':'#f85149'),borderRadius:3}}]}},options:{{scales:{{x:{{...T}},y:{{beginAtZero:true,title:{{display:true,text:'步数'}}}}}}}}}});

const wRhr={js(w_rhr)};
if(wRhr.length) C('rhrChart',{{type:'line',data:{{labels:wRhr.map(d=>d.date),datasets:[{{label:'静息心率(bpm)',data:wRhr.map(d=>d.value),borderColor:'#f85149',backgroundColor:'rgba(248,81,73,0.1)',fill:true}}]}},options:{{scales:{{x:T,y:{{title:{{display:true,text:'bpm'}}}}}}}}}});

const wHrMin={js(w_hr_min)},wHrMax={js(w_hr_max)},wHrAvg={js(w_hr_avg)};
if(wHrAvg.length) C('hrRangeChart',{{type:'line',data:{{labels:wHrAvg.map(d=>d.date),datasets:[{{label:'最高',data:wHrMax.map(d=>d.value),borderColor:'#f85149',backgroundColor:'rgba(248,81,73,0.1)',fill:'+1'}},{{label:'平均',data:wHrAvg.map(d=>d.value),borderColor:'#58a6ff'}},{{label:'最低',data:wHrMin.map(d=>d.value),borderColor:'#3fb950',backgroundColor:'rgba(63,185,80,0.1)',fill:'-1'}}]}},options:{{scales:{{x:T,y:{{title:{{display:true,text:'bpm'}}}}}}}}}});

const wHrv={js(w_hrv)};
if(wHrv.length) C('hrvChart',{{type:'line',data:{{labels:wHrv.map(d=>d.date),datasets:[{{label:'HRV(ms)',data:wHrv.map(d=>d.value),borderColor:'#bc8cff',backgroundColor:'rgba(188,140,255,0.1)',fill:true}}]}},options:{{scales:{{x:T,y:{{title:{{display:true,text:'ms'}}}}}}}}}});

const wSA={js(w_spo2_avg)},wSM={js(w_spo2_min)};
if(wSA.length) C('spo2Chart',{{type:'line',data:{{labels:wSA.map(d=>d.date),datasets:[{{label:'均值',data:wSA.map(d=>d.value),borderColor:'#58a6ff'}},{{label:'最低',data:wSM.map(d=>d.value),borderColor:'#f85149',borderDash:[4,4]}}]}},options:{{scales:{{x:T,y:{{min:85,max:100,title:{{display:true,text:'%'}}}}}}}}}});

const wSl={js(w_sleep)};
if(wSl.length) C('sleepChart',{{type:'bar',data:{{labels:wSl.map(d=>d.date),datasets:[{{label:'周均睡眠(h)',data:wSl.map(d=>d.value),backgroundColor:wSl.map(d=>d.value>=7?'#3fb950':d.value>=6?'#d29922':'#f85149'),borderRadius:3}}]}},options:{{scales:{{x:{{...T}},y:{{min:3,title:{{display:true,text:'小时'}}}}}}}}}});

const wD={js(w_deep)},wR={js(w_rem)},wC={js(w_core)};
if(wC.length) C('sleepStageChart',{{type:'bar',data:{{labels:wC.map(d=>d.date),datasets:[{{label:'深睡',data:wD.map(d=>d.value),backgroundColor:'#1f6feb',stack:'a'}},{{label:'REM',data:wR.map(d=>d.value),backgroundColor:'#bc8cff',stack:'a'}},{{label:'浅睡',data:wC.map(d=>d.value),backgroundColor:'#388bfd',stack:'a'}}]}},options:{{scales:{{x:{{...T,stacked:true}},y:{{stacked:true,title:{{display:true,text:'小时'}}}}}}}}}});

const v2={js(data['vo2max'])};
if(v2.length) C('vo2Chart',{{type:'line',data:{{labels:v2.map(d=>d.date),datasets:[{{label:'VO2 Max',data:v2.map(d=>d.value),borderColor:'#3fb950',backgroundColor:'rgba(63,185,80,0.1)',fill:true,elements:{{point:{{radius:3}}}}}}]}},options:{{scales:{{x:T,y:{{title:{{display:true,text:'mL/kg/min'}}}}}}}}}});

const wE={js(w_exercise)};
if(wE.length) C('exerciseChart',{{type:'bar',data:{{labels:wE.map(d=>d.date),datasets:[{{label:'周均运动(min/天)',data:wE.map(d=>d.value),backgroundColor:wE.map(d=>d.value>=30?'#3fb950':d.value>=15?'#d29922':'#f85149'),borderRadius:3}}]}},options:{{scales:{{x:T,y:{{beginAtZero:true,title:{{display:true,text:'分钟'}}}}}}}}}});

const rD={js(ring_data)};
if(rD.length) C('ringChart',{{type:'bar',data:{{labels:rD.map(d=>d.date),datasets:[{{label:'达成率(%)',data:rD.map(d=>d.value),backgroundColor:rD.map(d=>d.value>=80?'#3fb950':d.value>=50?'#d29922':'#f85149'),borderRadius:3}}]}},options:{{scales:{{x:{{grid:{{display:false}}}},y:{{max:100,title:{{display:true,text:'%'}}}}}}}}}});

const wCa={js(w_active_cal)};
if(wCa.length) C('calChart',{{type:'line',data:{{labels:wCa.map(d=>d.date),datasets:[{{label:'周均活动卡路里',data:wCa.map(d=>d.value),borderColor:'#db6d28',backgroundColor:'rgba(219,109,40,0.1)',fill:true}}]}},options:{{scales:{{x:T,y:{{beginAtZero:true,title:{{display:true,text:'kcal'}}}}}}}}}});

const wDl={js(w_daylight)};
if(wDl.length) C('daylightChart',{{type:'bar',data:{{labels:wDl.map(d=>d.date),datasets:[{{label:'周均日照(min)',data:wDl.map(d=>d.value),backgroundColor:wDl.map(d=>d.value>=60?'#3fb950':d.value>=30?'#d29922':'#f85149'),borderRadius:3}}]}},options:{{scales:{{x:T,y:{{beginAtZero:true,title:{{display:true,text:'分钟'}}}}}}}}}});

const wRe={js(w_resp)};
if(wRe.length) C('respChart',{{type:'line',data:{{labels:wRe.map(d=>d.date),datasets:[{{label:'呼吸频率(次/分)',data:wRe.map(d=>d.value),borderColor:'#58a6ff',backgroundColor:'rgba(88,166,255,0.1)',fill:true}}]}},options:{{scales:{{x:T,y:{{title:{{display:true,text:'次/分'}}}}}}}}}});

const bm={js(bm)};
if(bm.length) C('weightChart',{{type:'line',data:{{labels:bm.map(d=>d.date),datasets:[{{label:'体重(kg)',data:bm.map(d=>d.value),borderColor:'#f778ba',backgroundColor:'rgba(247,120,186,0.1)',fill:true,elements:{{point:{{radius:5}}}}}}]}},options:{{scales:{{x:T,y:{{title:{{display:true,text:'kg'}}}}}}}}}});
</script>
</body>
</html>"""
    return html


# ============================================================
# Part 4: Main — 一键运行
# ============================================================

def find_xml():
    """自动查找 Apple Health 导出的 XML 文件"""
    candidates = ["导出.xml", "export.xml", "Export.xml"]
    for name in candidates:
        if os.path.exists(name):
            return name
    # Search current dir
    for f in os.listdir("."):
        if f.endswith(".xml") and os.path.getsize(f) > 1_000_000:
            return f
    return None

def main():
    print("=" * 50)
    print("  Apple Health Export 一键分析工具")
    print("=" * 50)

    xml_file = find_xml()
    if not xml_file:
        print("\n错误: 找不到导出的 XML 文件！")
        print("请确保本脚本与「导出.xml」或「export.xml」在同一目录下。")
        sys.exit(1)

    print(f"\n[1/3] 解析 {xml_file} ...")
    handler = HealthHandler()
    parser = xml.sax.make_parser()
    parser.setContentHandler(handler)
    parser.parse(xml_file)
    print(f"  完成！共处理 {handler._count} 个 XML 元素。")

    data = handler.get_result()

    # Save JSON
    with open("health_data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"  -> health_data.json (完整解析数据)")

    print(f"\n[2/3] 生成分析摘要 ...")
    summary = generate_summary(data)
    with open("health_summary.txt", "w", encoding="utf-8") as f:
        f.write(summary)
    print(f"  -> health_summary.txt (可直接喂给 AI 分析)")

    print(f"\n[3/3] 生成可视化网页 ...")
    html = build_html(data)
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(html)
    print(f"  -> dashboard.html (浏览器打开查看)")

    print(f"\n{'=' * 50}")
    print("  全部完成！")
    print(f"{'=' * 50}")
    print(f"\n数据概览:")
    print(f"  导出日期: {data['export_date']}")
    if data['me'].get('dob'):
        print(f"  出生日期: {data['me']['dob']}  性别: {sex_zh(data['me'].get('sex',''))}")
    print(f"  步数记录: {len(data['daily_steps'])} 天")
    print(f"  心率记录: {len(data['daily_hr'])} 天")
    print(f"  睡眠记录: {len(data['sleep'])} 夜")
    print(f"  运动记录: {len(data['workouts'])} 次")
    print(f"\n使用方式:")
    print(f"  1. 浏览器打开 dashboard.html 查看可视化图表")
    print(f"  2. 将 health_summary.txt 复制给你的 AI 助手，让它分析健康状况")
    print(f"  3. health_data.json 包含完整数据，可供程序进一步处理")


if __name__ == "__main__":
    main()
