import os
import json
import subprocess
import pandas as pd
from openai import OpenAI

# ==========================================
# 核心 Agent 框架：复杂能源系统仿真与优化
# ==========================================

class EnergySystemAgentFramework:
    def __init__(self, api_key, base_url=None):
        """初始化 Agent 框架与大模型客户端"""
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = "gpt-4o" # 或其他支持长链推理的大模型
        
        # 设定本地仿真环境路径 (需根据实际情况修改)
        self.trnsys_exe_path = r"C:\Trnsys18\Exe\TrnEXE.exe"
        self.deck_file_path = r".\simulation_deck\dual_source_heat_pump.dck"
        self.results_path = r".\simulation_deck\results_cop_power.csv"

    # ------------------------------------------
    # Agent 1: 代码生成 Agent
    # ------------------------------------------
    def code_generation_agent(self, task_description, template_str=None):
        """
        负责编写符合规范的 Fortran (Type模块) 或 MATLAB 脚本。
        严格要求调用 REFPROP 进行物性计算。
        """
        print("[Agent 1] 代码生成 Agent 正在运行...")
        
        system_prompt = (
            "你是一个专业的工程热物理与能源系统仿真研发工程师。你的任务是编写控制逻辑和自定义模块代码。\n"
            "严格规则：\n"
            "1. 所有的热力学物性计算必须使用 NIST REFPROP 官方接口，绝对禁止使用 CoolProp 或其他替代品。\n"
            "2. 生成的代码必须包含真实的物理计算逻辑，不允许使用伪造数据或占位符。\n"
            "3. 如果提供了 Fortran 代码模板，必须严格遵循该模板的结构（如 Parameters, Inputs, Outputs 的定义方式）。"
        )
        
        user_prompt = f"任务描述：{task_description}\n"
        if template_str:
            user_prompt += f"\n请遵循以下代码模板结构：\n{template_str}"

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.2 # 代码生成需要低温度以保证准确性
        )
        
        code_result = response.choices[0].message.content
        # 实际应用中，这里应添加将代码写入 .f90 或 .m 文件并调用编译器 (如 Intel Fortran) 的逻辑
        print("[Agent 1] 代码生成完成。")
        return code_result

    # ------------------------------------------
    # Agent 2: 调度与执行 Agent
    # ------------------------------------------
    def scheduling_agent(self, params_dict):
        """
        负责将优化参数写入仿真环境，并静默执行 TRNSYS/MATLAB 联合仿真。
        """
        print(f"[Agent 2] 调度 Agent 正在配置参数并启动仿真: {params_dict}")
        
        # 1. 更新 TRNSYS Deck 文件或 MATLAB 初始化脚本中的参数
        # (此处为逻辑示意：实际需用正则或专用解析器修改 .dck 或 .m 文件)
        self._update_simulation_parameters(params_dict)
        
        # 2. 调用真实的物理仿真 (TRNSYS 18.02)
        try:
            # /h 参数用于隐藏 TRNSYS 运行界面，实现自动化无头运行
            command = f'"{self.trnsys_exe_path}" "{self.deck_file_path}" /h'
            subprocess.run(command, shell=True, check=True)
            print("[Agent 2] 全年能效模拟运行完毕。")
            
            # 3. 读取仿真生成的真实物理结果 (确保结果非虚假数据)
            return self._read_simulation_results()
            
        except subprocess.CalledProcessError as e:
            print(f"[Agent 2] 仿真执行失败: {e}")
            return None

    # ------------------------------------------
    # Agent 3: 推理优化 Agent
    # ------------------------------------------
    def reasoning_optimization_agent(self, current_params, simulation_results, target_cop):
        """
        基于仿真运行数据（COP、功耗）进行长链推理，分析瓶颈并提出下一轮迭代参数。
        """
        print("[Agent 3] 推理优化 Agent 正在分析数据...")
        
        # 提取关键性能指标 (如冬季供暖季平均 COP，系统总功耗等)
        avg_cop = simulation_results['COP'].mean()
        total_power = simulation_results['Power_kW'].sum()
        
        system_prompt = (
            "你是一个具备深度逻辑推理能力的能源系统优化专家。你正在优化一个相变储能集成的太阳能-空气双源热泵系统。\n"
            "请基于当前的运行参数和仿真结果（如 COP 偏低或特定工况下耗电激增），进行长链推理分析，并输出下一轮优化的参数建议。\n"
            "输出格式必须是一段 JSON，包含 'reasoning' (分析过程) 和 'next_params' (更新后的参数字典)。"
        )
        
        user_prompt = (
            f"当前参数配置: {json.dumps(current_params)}\n"
            f"仿真结果简述: 平均 COP = {avg_cop:.2f}, 总功耗 = {total_power:.2f} kWh\n"
            f"目标要求: 将系统平均 COP 提升至 {target_cop} 以上。\n"
            "请分析可能的原因（如集热面积与储热容量不匹配、压缩机启停逻辑不佳），并给出下一轮参数。"
        )

        response = self.client.chat.completions.create(
            model=self.model,
            response_format={ "type": "json_object" },
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7
        )
        
        analysis = json.loads(response.choices[0].message.content)
        print(f"[Agent 3] 推理逻辑:\n{analysis.get('reasoning')}")
        return analysis.get('next_params'), avg_cop

    # ------------------------------------------
    # 辅助方法
    # ------------------------------------------
    def _update_simulation_parameters(self, params_dict):
        """将参数写入配置文件的实际逻辑 (需根据具体文件格式实现)"""
        # TODO: 使用正则表达式替换 .dck 文件中的 EQUATIONS 块变量，或修改 MATLAB .m 文件
        pass
        
    def _read_simulation_results(self):
        """读取 TRNSYS 打印的组件输出文件 (Type 25)"""
        if os.path.exists(self.results_path):
            df = pd.read_csv(self.results_path, sep='\t', skiprows=1) # 假设 TRNSYS 输出带表头
            return df
        else:
            # 返回空 DataFrame 以防报错，实际应用中应抛出异常
            return pd.DataFrame({'COP': [0], 'Power_kW': [0]})

    # ------------------------------------------
    # 主干调度循环
    # ------------------------------------------
    def run_auto_optimization_loop(self, initial_params, target_cop, max_iterations=5):
        """执行闭环优化工作流"""
        print("\n" + "="*50)
        print("启动系统闭环优化工作流...")
        print("="*50)
        
        current_params = initial_params
        
        for i in range(max_iterations):
            print(f"\n--- 第 {i+1} 轮迭代 ---")
            
            # 执行仿真
            results_df = self.scheduling_agent(current_params)
            
            if results_df is None or results_df.empty or results_df['COP'].iloc[0] == 0:
                print("未获取到有效仿真数据，请检查 TRNSYS/MATLAB 执行逻辑。")
                break
                
            # 推理与参数优化
            next_params, current_cop = self.reasoning_optimization_agent(current_params, results_df, target_cop)
            
            print(f"当前轮次性能 -> 平均 COP: {current_cop:.2f}")
            
            if current_cop >= target_cop:
                print(f"\n[成功] 达到目标能效！最终优化参数: {current_params}")
                break
                
            current_params = next_params
            print(f"下一轮将采用新参数: {current_params}")

# ==========================================
# 运行示例
# ==========================================
if __name__ == "__main__":
    # 需替换为你真实的大模型 API 密钥
    API_KEY = "your_openai_api_key_here"
    
    agent_framework = EnergySystemAgentFramework(api_key=API_KEY)
    
    # 1. (可选) 让 Agent 生成某段定制化的控制逻辑代码
    # agent_framework.code_generation_agent(
    #     task_description="编写一段利用 REFPROP 计算 R134a 在不同压力下比焓的函数", 
    #     template_str="[此处输入你保存的 Fortran 结构模板]"
    # )
    
    # 2. 启动联合仿真与推理闭环
    # 初始参数设定 (例如：太阳能集热器面积, PCM储热模块体积)
    init_params = {
        "Collector_Area": 10.0, 
        "PCM_Volume": 1.5,
        "Compressor_Freq_Max": 60
    }
    
    # 目标 COP 设为 3.5，最多迭代 5 次
    agent_framework.run_auto_optimization_loop(initial_params=init_params, target_cop=3.5, max_iterations=5)