上次的ir设计：

```json
{
  "rule_id": "...",
  "rule_type": "...",
  "priority": 5,
  "conditions": {...},
  "effects": [...],
  "exception_of": null,
  "source_text": "原始条款"
}
```



改进了一下：

```json
 {
        "id": 1,
        "policy": "北京大学国内差旅费管理暂行办法",
        "nl": "因教学科研业务出差，一类人员可乘坐火车软席。",
        "ir": {
            "expense_type": "transport_intercity",
            "rule_id": "PKU_DOMESTIC_TRAVEL_RESEARCH_TRAIN_CLASS1",
            "rule_type": "default",
            "priority": 10,
            "conditions": {
                "logic": "AND",
                "items": [
                    {
                        "field": "business_type",
                        "operator": "equal",
                        "value": "teaching_research"
                    },
                    {
                        "field": "employee_level",
                        "operator": "equal",
                        "value": "class_1"
                    },
                    {
                        "field": "transport_type",
                        "operator": "equal",
                        "value": "train"
                    }
                ]
            },
            "effects": [
                {
                    "field": "transport_class_train",
                    "action": "max_allowed",
                    "value": "soft_seat"
                }
            ],
            "exception_of": null,
            "source_text": "因教学科研业务出差，一类人员可乘坐火车软席。"
        }
    }
```



```json
{
        "id": 31,
        "policy": "北京大学国内差旅费管理暂行办法",
        "nl": "一类人员出差，因工作需要，随行一人可乘坐同等级交通工具。",
        "ir": {
            "expense_type": "transport_intercity",
            "rule_id": "PKU_DOMESTIC_TRAVEL_COMPANION_CLASS1",
            "rule_type": "exception",
            "priority": 20,
            "conditions": {
                "logic": "AND",
                "items": [
                    {
                        "field": "employee_level",
                        "operator": "equal",
                        "value": "class_1"
                    },
                    {
                        "field": "companion_count",
                        "operator": "less_equal",
                        "value": 1
                    }
                ]
            },
            "effects": [
                {
                    "field": "companion_transport_class",
                    "action": "same_as",
                    "value": "employee_transport_class"
                }
            ],
            "exception_of": [
                "PKU_DOMESTIC_TRAVEL_RESEARCH_TRAIN_CLASS1",
                "PKU_DOMESTIC_TRAVEL_RESEARCH_HIGHSPEEDTRAIN_CLASS1",
                "PKU_DOMESTIC_TRAVEL_RESEARCH_SOFTTRAIN_CLASS1",
                "PKU_DOMESTIC_TRAVEL_RESEARCH_SHIP_CLASS1",
                "PKU_DOMESTIC_TRAVEL_RESEARCH_AIRPLANE_CLASS1",
                "PKU_DOMESTIC_TRAVEL_OTHER_TRAIN_CLASS1",
                "PKU_DOMESTIC_TRAVEL_OTHER_HIGHSPEEDTRAIN_CLASS1",
                "PKU_DOMESTIC_TRAVEL_OTHER_SOFTTRAIN_CLASS1",
                "PKU_DOMESTIC_TRAVEL_OTHER_SHIP_CLASS1",
                "PKU_DOMESTIC_TRAVEL_OTHER_AIRPLANE_CLASS1"
            ],
            "source_text": "一类人员出差，因工作需要，随行一人可乘坐同等级交通工具。"
        }
    }
```



```json
{
        "id": 32,
        "policy": "北京大学国内差旅费管理暂行办法",
        "nl": "乘坐夕发朝至列车的，出差人员可据实报销软卧车票。",
        "ir": {
            "expense_type": "transport_intercity",
            "rule_id": "PKU_DOMESTIC_TRAVEL_TRAIN_OVERNIGHT",
            "rule_type": "exception",
            "priority": 20,
            "conditions": {
                "logic": "AND",
                "items": [
                    {
                        "field": "transport_type",
                        "operator": "equal",
                        "value": "train"
                    },
                    {
                        "field": "train_schedule_type",
                        "operator": "equal",
                        "value": "overnight"
                    }
                ]
            },
            "effects": [
                {
                    "field": "transport_class_train",
                    "action": "max_allowed",
                    "value": "soft_seat"
                }
            ],
            "exception_of": [
                "PKU_TRAVEL_RESEARCH_TRAIN_CLASS1",
                "PKU_TRAVEL_RESEARCH_TRAIN_CLASS2",
                "PKU_TRAVEL_RESEARCH_TRAIN_CLASS3",
                "PKU_DOMESTIC_TRAVEL_OTHER_TRAIN_CLASS1",
                "PKU_DOMESTIC_TRAVEL_OTHER_TRAIN_CLASS2",
                "PKU_DOMESTIC_TRAVEL_OTHER_TRAIN_CLASS3"
            ],
            "source_text": "乘坐夕发朝至列车的，出差人员可据实报销软卧车票。"
        }
    }
```



主要添加的字段：

policy：定位政策文本的来源。此外，按照文件分为不同的规则库，将来某一条报销信息进来时，会进入不同的规则库中进行比对。

expense_type：费用的类别，《北京大学国内差旅费管理暂行办法》中，就分为四类：城市间交通费用、伙食补助费、住宿费以及市内交通费。

使用大模型新建某一政策的规则库时，需要定义好这一个文本中的规则费用类别，如《北京大学野外考察差旅费管理暂行办法》中，主要分为：城市间交通费、野外考察工作出行费（租车费）、住宿费、伙食补助费以及市内交通费。



![image-20260310222221901](G:\cs_learning\invoice2table\assets\image-20260310222221901.png)



结合大模型，针对IR做了一个IR解释功能：

![image-20260310222542000](G:\cs_learning\invoice2table\assets\image-20260310222542000.png)



![image-20260310222646972](G:\cs_learning\invoice2table\assets\image-20260310222646972.png)



当使用大模型将文本转到IR时，可以通过该模块将IR转回自然语言，使得财务人员可以进行判断，进行入库与否的审核。通过则入库，否则重回NL转IR步骤，修改IR。



IR转规则引擎：

目前该阶段还在调试。有些问题。

![image-20260310224241325](G:\cs_learning\invoice2table\assets\image-20260310224241325.png)







