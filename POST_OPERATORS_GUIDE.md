# 后处理类算子说明文档

## 概述
为 `ReimbursementPipeline` 类补充了三个后处理算子（Post-processing Operators），用于计算出差费用补助。

---

## 算子5：计算行程天数
### 方法名
```python
op_calculate_trip_days(self) -> int
```

### 功能描述
根据所有行程的第一程出发时间和最后一程出发时间，计算整个出差的天数。

### 计算逻辑
- 对所有行程按时间排序
- 取第一程的出发时间作为开始日期
- 取最后一程的出发时间作为结束日期
- 天数 = (结束日期 - 开始日期).days + 1

### 示例
```python
# 若出差跨度为 7月15日 - 7月20日
trip_days = pipeline.op_calculate_trip_days()
# 返回值: 6 天
```

### 参数
无

### 返回值
- `int`: 出差天数

---

## 算子6：判断旺季
### 方法名
```python
op_check_peak_season(self, trip: Trip, peak_season_config: Dict[str, List[tuple]]) -> bool
```

### 功能描述
根据目的地城市和出发时间的月份，判断该行程是否为旺季。

### 计算逻辑
1. 从 `CITY_MASTER_MAP` 中获取目的地城市的标准代码（如 "上海虹桥" -> "SH"）
2. 从配置中查询该城市的旺季月份范围
3. 比对行程的出发月份是否在旺季范围内

### 旺季配置示例
```python
PEAK_SEASON_CONFIG = {
    "BJ": [(4, 5), (9, 10)],    # 北京：5月、10月
    "SH": [(3, 3), (7, 8)],     # 上海：3月、7-8月
    "CD": [(4, 5), (9, 10)],    # 成都：5月、10月
    "HH": [(5, 8)],             # 怀化：5-8月（夏季旅游高峰）
    "GZ": [(10, 11)],           # 广州：10-11月
}
```

### 参数
- `trip` (Trip): 行程对象
- `peak_season_config` (Dict): 旺季配置字典

### 返回值
- `bool`: `True` 表示旺季，`False` 表示淡季

### 示例
```python
# 7月15日到怀化
trip = Trip(..., dest_city="怀化南", start_time=datetime(2025, 7, 15))
is_peak = pipeline.op_check_peak_season(trip, PEAK_SEASON_CONFIG)
# 返回值: True (7月属于怀化的旺季)
```

---

## 算子7：计算住宿费补助
### 方法名
```python
op_calculate_accommodation_subsidy(self, 
                                  trip_days: int, 
                                  city: str,
                                  level: str,
                                  is_peak_season: bool,
                                  accommodation_config: Dict) -> float
```

### 功能描述
根据出差天数、目的地城市、人员职级和是否旺季，计算住宿费补助金额。

### 计算逻辑
1. 根据城市和职级，从配置表中查询相应的日补助标准
2. 根据是否旺季，选择相应的补助率（旺季通常更高）
3. 补助天数 = 总出差天数 - 1（最后一天不计住宿）
4. 总补助 = 补助天数 × 日补助标准

### 住宿费标准表格示例
```python
ACCOMMODATION_STANDARD = {
    "BJ": {
        "staff": {"normal": 150, "peak": 180},
        "manager": {"normal": 250, "peak": 300},
        "director": {"normal": 400, "peak": 480}
    },
    "SH": {
        "staff": {"normal": 180, "peak": 220},
        "manager": {"normal": 300, "peak": 360},
        "director": {"normal": 450, "peak": 540}
    },
    "CD": {
        "staff": {"normal": 120, "peak": 150},
        "manager": {"normal": 200, "peak": 250},
        "director": {"normal": 350, "peak": 420}
    },
    "HH": {
        "staff": {"normal": 100, "peak": 130},
        "manager": {"normal": 150, "peak": 200},
        "director": {"normal": 250, "peak": 320}
    }
}
```

### 参数
- `trip_days` (int): 出差总天数
- `city` (str): 城市代码（如 "BJ", "SH"）
- `level` (str): 人员职级（如 "staff", "manager", "director"）
- `is_peak_season` (bool): 是否为旺季
- `accommodation_config` (Dict): 住宿费标准配置字典

### 返回值
- `float`: 住宿费补助（元）

### 示例
```python
# 计算 manager 级员工在上海出差 6 天（旺季）的住宿补助
subsidy = pipeline.op_calculate_accommodation_subsidy(
    trip_days=6,
    city="SH",
    level="manager",
    is_peak_season=True,
    accommodation_config=ACCOMMODATION_STANDARD
)
# 返回值: 1800.0
# 计算过程: (6 - 1) × 360 = 1800 元
```

---

## 整体流程示例

```python
# 初始化管道
user = UserProfile(user_id="U001", name="王芳", level="manager")
pipeline = ReimbursementPipeline(user)

# 1. 解析行程数据
trip1 = pipeline.op_parse_invoice(json_data_1)
trip2 = pipeline.op_parse_invoice(json_data_2)

# 2. 验证行程合规性
pipeline.op_validate_identity(trip1)
pipeline.op_check_standard(trip1)

# 3. 闭环校验
pipeline.op_check_chain_closed_loop()

# ===== 后处理流程 =====

# 4. 计算行程天数
trip_days = pipeline.op_calculate_trip_days()  # 6 天

# 5. 为每个行程计算补助
for trip in pipeline.trips:
    dest_city = CITY_MASTER_MAP.get(trip.dest_city, trip.dest_city)
    is_peak = pipeline.op_check_peak_season(trip, PEAK_SEASON_CONFIG)
    subsidy = pipeline.op_calculate_accommodation_subsidy(
        trip_days=trip_days,
        city=dest_city,
        level=user.level,
        is_peak_season=is_peak,
        accommodation_config=ACCOMMODATION_STANDARD
    )
    
    print(f"住宿补助: ¥{subsidy:.2f}")
```

---

## 配置建议

### 1. 旺季配置维护
- 应定期根据实际旅游高峰期更新
- 不同城市的旺季时间段可能不同
- 建议存储在数据库或独立配置文件中

### 2. 住宿费标准维护
- 应根据公司政策定期更新
- 需要与 HR 部门同步
- 建议按年度发布标准

### 3. 城市代码映射
- 已在 `CITY_MASTER_MAP` 中定义
- 支持多个别名对应同一城市
- 可根据需要扩展

---

## 测试用例

参考文件：`test_post_operators.py`

包含 3 个完整的测试场景：
1. **淡季单程出差**：北京出发到上海（2月份 = 淡季）
2. **旺季往返出差**：北京 → 怀化 → 北京（7月份 = 旺季）
3. **多城市混合出差**：北京 → 上海 → 成都 → 北京（3月份混合场景）

运行方式：
```bash
python test_post_operators.py
```

---

## 注意事项

1. **天数计算**：包括出发日期和到达日期（不去重）
2. **住宿不计**：最后一天回程时不计算住宿费
3. **旺季优先**：如果出差跨越旺季和淡季，每程行程按其出发日期的季节分别计算
4. **城市归一化**：必须使用 `CITY_MASTER_MAP` 进行城市代码转换
5. **级别检查**：职级必须在配置中存在，否则返回 0 元补助

