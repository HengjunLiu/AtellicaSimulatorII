#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LIS ASTM协议混入类 - 消息构建、解析和校验
"""

from datetime import datetime


class ASTMProtocolMixin:
    """ASTM协议相关操作：消息解析、构建、校验和"""

    def _send_ack(self):
        """发送确认消息"""
        # ASTM确认消息（简单ACK）
        with self.connection_lock:
            if self.is_connected and self.client_socket:
                try:
                    ack_msg = '\x06'  # ACK字符
                    self.client_socket.sendall(ack_msg.encode('ascii'))
                    self.logger.log_lis(f"S: ACK")
                except Exception as e:
                    self.logger.error(f"Error sending ACK: {str(e)}")

    def _process_buffer_with_eot(self):
        """处理包含EOT字符的缓冲区数据"""
        while '\x04' in self.buffer:
            # 找到EOT字符位置
            eot_pos = self.buffer.find('\x04')
            if eot_pos == -1:
                break

            # 提取完整消息（从当前位置到EOT）
            full_message = self.buffer[:eot_pos]
            # 移除已处理的消息和EOT字符
            self.buffer = self.buffer[eot_pos + 1:]

            # 处理完整消息
            if full_message.strip():
                # 处理ASTM消息
                self._process_message(full_message)

    def _process_message(self, message):
        """处理ASTM消息

        Args:
            message: ASTM消息
        """
        try:
            # 忽略功能字符：EOT(0x04), ENQ(0x05), ACK(0x06), CR(0x0d), LF(0x0a)
            # 以及校验和部分（通常在ETX之后）
            functional_chars = ['\x04', '\x05', '\x06', '\x0d', '\x0a']
            filtered_message = message

            # 移除功能字符
            for char in functional_chars:
                filtered_message = filtered_message.replace(char, '')

            # 移除ETX之后的校验和部分
            etx_pos = filtered_message.find('\x03')
            if etx_pos != -1:
                filtered_message = filtered_message[:etx_pos]

            # 如果过滤后消息为空，直接返回
            if not filtered_message.strip():
                return

            # 解析消息（使用原始消息进行记录分离，因为过滤可能会影响记录边界）
            records = message.split(self.RECORD_SEP)
            if not records:
                return

            # 处理每个记录
            patient_info = {}
            current_sample = None
            test_orders = []
            is_query_response = False

            for i, record in enumerate(records):
                # 对每个记录也进行过滤
                filtered_record = record
                for char in functional_chars:
                    filtered_record = filtered_record.replace(char, '')

                # 移除ETX之后的校验和部分
                etx_pos = filtered_record.find('\x03')
                if etx_pos != -1:
                    filtered_record = filtered_record[:etx_pos]

                filtered_record = filtered_record.replace('\x02', '')
                filtered_record = filtered_record.strip()
                if not filtered_record:
                    continue

                # 提取记录类型，处理可能的数字前缀
                record_type = filtered_record[0]
                # 如果第一个字符是数字，找到第一个非数字字符作为记录类型
                if record_type.isdigit():
                    for char in filtered_record:
                        if not char.isdigit():
                            record_type = char
                            break

                fields = filtered_record.split(self.FIELD_SEP)

                # 处理第一个字段（可能包含记录类型和数字前缀）
                if fields:
                    # 去掉第一个字段中的数字前缀，保留记录类型
                    first_field = fields[0]
                    if first_field:
                        # 找到第一个非数字字符
                        non_digit_start = 0
                        while non_digit_start < len(first_field) and first_field[non_digit_start].isdigit():
                            non_digit_start += 1
                        # 如果有非数字字符，提取出来作为新的第一个字段
                        if non_digit_start < len(first_field):
                            fields[0] = first_field[non_digit_start:]
                        else:
                            # 如果全是数字，保持原样
                            pass

                if record_type == self.RECORD_TYPE_HEADER:
                    # 处理头记录
                    self._handle_header_record(fields)
                    # 检查是否是查询响应（消息控制ID为Q）
                    if len(fields) >= 5 and fields[4] == 'Q':
                        is_query_response = True

                elif record_type == self.RECORD_TYPE_PATIENT:
                    # 处理患者记录
                    patient_info = self._parse_patient_record(fields)

                elif record_type == self.RECORD_TYPE_ORDER:
                    # 处理订单记录
                    order_info = self._parse_order_record(fields)
                    if order_info:
                        current_sample = order_info['sample_id']
                        test_orders = order_info['tests']

                        # 检查收到的样本ID是否与发送的查询条码一致
                        barcode_match = True
                        if self.current_query_barcode and current_sample:
                            if self.current_query_barcode != current_sample:
                                # 条码不一致，提示报错
                                error_msg = f"条码不一致: 发送查询 {self.current_query_barcode}, 收到订单 {current_sample}"
                                self.logger.error(error_msg)
                                self.logger.log_lis(f"ERROR: {error_msg}")
                                # 调用错误回调函数通知UI
                                if self.error_callback:
                                    self.error_callback(error_msg)
                                # 恢复到空闲状态
                                self.state = 'idle'
                                # 清空当前查询条码
                                self.current_query_barcode = None
                                # 标记条码不匹配
                                barcode_match = False
                                # 跳过后续处理
                                continue

                        # 只有条码匹配时才继续处理
                        if not barcode_match:
                            continue

                elif record_type == self.RECORD_TYPE_TERMINATOR:
                    # 处理终止记录
                    if current_sample:
                        if test_orders:
                            # 检查条码一致性
                            barcode_match = True
                            if self.current_query_barcode:
                                if self.current_query_barcode != current_sample:
                                    # 条码不一致，提示报错
                                    error_msg = f"条码不一致: 发送查询 {self.current_query_barcode}, 收到订单 {current_sample}"
                                    self.logger.error(error_msg)
                                    self.logger.log_lis(f"ERROR: {error_msg}")
                                    # 调用错误回调函数通知UI
                                    if self.error_callback:
                                        self.error_callback(error_msg)
                                    # 恢复到空闲状态
                                    self.state = 'idle'
                                    # 标记条码不匹配
                                    barcode_match = False

                            # 只有条码匹配时才处理
                            if barcode_match:
                                # 接收样本
                                self._receive_sample(
                                    current_sample, test_orders, patient_info)

                                # 如果是查询响应，将结果存储到响应缓存
                                if is_query_response:
                                    with self.response_cache_lock:
                                        self.response_cache[self.current_query_barcode] = test_orders
                                else:
                                    # 即使不是查询响应，也存储到缓存，以便get_apply方法可以获取
                                    with self.response_cache_lock:
                                        self.response_cache[self.current_query_barcode] = test_orders

                        # 处理完成后清空当前查询条码
                        if self.current_query_barcode:
                            self.current_query_barcode = None
                            # 恢复到空闲状态
                            self.state = 'idle'

        except Exception as e:
            self.logger.error(f"Error processing LIS message: {str(e)}")

    def _handle_header_record(self, fields):
        """处理ASTM头记录

        Args:
            fields: 记录字段列表
        """
        pass

    def _parse_patient_record(self, fields):
        """解析患者记录

        Args:
            fields: 记录字段列表

        Returns:
            dict: 患者信息
        """
        patient_info = {}

        if len(fields) >= 2:
            patient_info['patient_id'] = fields[1] if fields[1] else ''

        if len(fields) >= 3:
            # 患者姓名字段（格式：LastName^FirstName^MiddleName^Suffix）
            name_components = fields[2].split(
                self.COMPONENT_SEP) if fields[2] else []
            if len(name_components) > 0:
                patient_info['last_name'] = name_components[0]
            if len(name_components) > 1:
                patient_info['first_name'] = name_components[1]

        if len(fields) >= 4:
            patient_info['dob'] = fields[3] if fields[3] else ''

        if len(fields) >= 5:
            patient_info['gender'] = fields[4] if fields[4] else ''

        return patient_info

    def _parse_order_record(self, fields):
        """解析订单记录

        Args:
            fields: 记录字段列表

        Returns:
            dict: 订单信息
        """
        order_info = {
            'sample_id': '',
            'tests': []
        }

        if len(fields) >= 3:
            # 提取样本ID (SampleIdentifier)
            sample_id = fields[2].strip()
            if sample_id:
                order_info['sample_id'] = sample_id

        if len(fields) >= 5:
            # 提取测试请求 (Request)
            request_field = fields[4].strip()
            if request_field:
                # 处理重复的测试请求（使用反斜杠分隔）
                if '\\' in request_field:
                    requests = request_field.split('\\')
                    for req in requests:
                        req = req.strip()
                        if req:
                            # 处理组件分隔符
                            if self.COMPONENT_SEP in req:
                                parts = req.split(self.COMPONENT_SEP)
                                # 测试代码通常在第四部分 (^ ^ ^ Test ^ ...)
                                if len(parts) >= 4:
                                    test_code = parts[3].strip()
                                    if test_code:
                                        order_info['tests'].append(test_code)
                            else:
                                order_info['tests'].append(req)
                else:
                    # 单个测试请求
                    if self.COMPONENT_SEP in request_field:
                        parts = request_field.split(self.COMPONENT_SEP)
                        # 测试代码通常在第四部分 (^ ^ ^ Test ^ ...)
                        if len(parts) >= 4:
                            test_code = parts[3].strip()
                            if test_code:
                                order_info['tests'].append(test_code)
                    else:
                        order_info['tests'].append(request_field)

        # 额外检查：如果没有找到样本ID，尝试其他字段
        if not order_info['sample_id']:
            for i, field in enumerate(fields):
                field = field.strip()
                if field and field.isdigit() and len(field) >= 5:
                    order_info['sample_id'] = field
                    break

        return order_info

    def _build_result_message(self, sample_info):
        """构建ASTM结果消息
        Args:
            sample_info: 样本信息
        Returns:
            str: ASTM结果消息
        """
        # 获取当前时间
        now = datetime.now()
        date_time_str = now.strftime('%Y%m%d%H%M%S')
        date_str = now.strftime('%Y%m%d')
        time_str = now.strftime('%H%M%S')

        # 构建消息
        message = []

        # 添加头记录（按照示例格式）
        header_record = [
            '1' + self.RECORD_TYPE_HEADER,  # 在H前面加数字1
            '\\^&',                     # 字段分隔符定义
            '',                          # 保留字段
            '',                          # 保留字段
            'UIW_LIS',                   # 发送方ID（按照示例）
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            'LIS_ID',                    # 消息控制ID（按照示例）
            '',                          # 保留字段
            'P',                         # 处理标志（按照示例）
            '',                          # 保留字段
            date_time_str                # 消息日期时间
        ]
        message.append(self.FIELD_SEP.join(header_record))

        # 添加患者记录（按照示例格式）
        patient_record = [
            self.RECORD_TYPE_PATIENT,
            '1'                          # 序列号
        ]
        message.append(self.FIELD_SEP.join(patient_record))

        # 添加订单记录（按照示例格式）
        sample_id = sample_info['sample_id']
        tests = list(sample_info['results'].keys())
        test_code = tests[0] if tests else ''

        order_record = [
            self.RECORD_TYPE_ORDER,
            '1',                        # 序列号
            sample_id,                  # 样本ID
            '',                          # 保留字段
            f"^^^{test_code}^^^1",       # 测试请求
            'R',                         # 优先级（按照示例）
            '',                          # 保留字段
            date_time_str,               # 样本采集时间
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            'Serum',                     # 样本类型（按照示例）
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            'F'                          # 样本状态（已完成）
        ]
        message.append(self.FIELD_SEP.join(order_record))

        # 添加制造商信息记录（按照示例格式）
        manufacturer_record = [
            'M',                        # 记录类型
            '1',                        # 序列号
            'SHD^CEN:NG^V1^O',           # 制造商信息（按照示例）
            'RD',                        # 参考数据（按照示例）
            '1379UN'                     # 单位（按照示例）
        ]
        message.append(self.FIELD_SEP.join(manufacturer_record))

        # 添加结果记录和注释记录（按照示例格式）
        results = sample_info['results']
        for i, (test_code, result_info) in enumerate(results.items(), 1):
            # 添加结果记录
            result_record = [
                self.RECORD_TYPE_RESULT,
                str(i),                    # 序列号
                f"^^^{test_code}^^^1^RLU^{test_code}#0",  # 测试信息（按照示例格式）
                str(result_info['value']),  # 结果值
                result_info['unit'],  # 单位
                '',  # 参考范围
                '',  # 标志
                '',  # 异常标志
                'F',  # 结果状态（已完成）
                '',  # 保留字段
                '1234^No Review',  # 审核信息（按照示例）
                '',  # 保留字段
                '',  # 保留字段
                date_time_str,  # 测试时间
                'SP01066^CM01256'  # 操作者信息（按照示例）
            ]
            message.append(self.FIELD_SEP.join(result_record))

            # 添加注释记录
            comment_record = [
                'C',                        # 记录类型
                '1',                        # 序列号
                '',                          # 保留字段
                'PREAG^200801',              # 注释内容（按照示例）
                'G'                          # 注释类型（按照示例）
            ]
            message.append(self.FIELD_SEP.join(comment_record))

        # 添加终止记录（按照示例格式）
        terminator_record = [
            self.RECORD_TYPE_TERMINATOR,
            '1',  # 消息中的记录数
            'N'   # 校验和标志（按照示例）
        ]
        message.append(self.FIELD_SEP.join(terminator_record))

        # 组合消息，添加记录分隔符
        astm_message = self.RECORD_SEP.join(message) + self.RECORD_SEP

        # 添加STX、ETX和校验和
        stx = '\x02'  # 开始传输字符
        etx = '\x03'  # 结束传输字符
        lf = '\x0a'   # 换行符

        # 计算校验和（Atellica Solution二进制和算法）
        # 校验和覆盖范围：从头部的第二个字符到校验和本身之前的尾部最后一个字符
        # 使用二进制和算法，取模256
        checksum = 0

        # 计算消息内容和ETX的校验和
        message_plus_etx = astm_message + etx

        # 计算拼接后整个字符串的校验和（二进制和，取模256）
        for char in message_plus_etx:
            checksum += ord(char)
        checksum %= 256  # 取模256

        # 确保校验和是两位十六进制格式
        checksum_hex = f'{checksum:02X}'

        # 验证校验和计算
        self.logger.log_lis(
            f"Checksum calculation: message='{repr(astm_message)}', checksum={checksum_hex}")

        # 构建最终消息（按照示例格式：STX + 消息 + ETX + 校验和 + CR + LF）
        final_message = stx + astm_message + etx + checksum_hex + self.RECORD_SEP + lf

        # 验证校验和计算是否正确
        self.logger.log_lis(
            f"Checksum calculation: message length={len(astm_message)}, checksum={checksum_hex}")

        self.logger.log_lis(
            f"Built result message for sample {sample_info['sample_id']}")
        self.logger.log_lis(f"Result message content: {repr(final_message)}")

        return final_message

    def _build_query_message(self, barcode):
        """构建查询申请项目的ASTM消息
        Args:
            barcode: 样本条码
        Returns:
            str: ASTM查询消息
        """
        # 获取当前时间
        now = datetime.now()
        date_time_str = now.strftime('%Y%m%d%H%M%S')

        # 构建消息
        message = []

        # 添加头记录（按照示例格式）
        header_record = [
            '1' + self.RECORD_TYPE_HEADER,  # 在H前面加数字1
            '\\^&',                     # 字段分隔符定义
            '',                          # 保留字段
            '',                          # 保留字段
            'UIW_LIS',                   # 发送方ID（按照示例）
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            'LIS_ID',                    # 消息控制ID（按照示例）
            '',                          # 保留字段
            'P',                         # 处理标志（按照示例）
            '',                          # 保留字段
            date_time_str                # 消息日期时间
        ]
        message.append(self.FIELD_SEP.join(header_record))

        # 添加查询记录（按照示例格式）
        query_record = [
            'Q',                        # 查询记录类型
            '1',                        # 记录序号
            '^' + barcode,              # 样本ID/条码（前面加^）
            '^' + barcode,              # 重复条码（按照示例）
            'ALL',                      # 测试请求（按照示例）
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            '',                          # 保留字段
            'O'                          # 订单标志（按照示例）
        ]
        message.append(self.FIELD_SEP.join(query_record))

        # 添加终止记录（按照示例格式）
        terminator_record = [
            self.RECORD_TYPE_TERMINATOR,
            '1',  # 消息中的记录数
            'N'   # 校验和标志（按照示例）
        ]
        message.append(self.FIELD_SEP.join(terminator_record))

        # 组合消息，添加记录分隔符
        astm_message = self.RECORD_SEP.join(message) + self.RECORD_SEP

        # 在1前面加stx，最后加校验
        stx = '\x02'  # 开始传输字符
        etx = '\x03'  # 结束传输字符
        lf = '\x0a'   # 换行符（按照示例）

        # 计算校验和（Atellica Solution二进制和算法）
        # 校验和覆盖范围：从头部的第二个字符到校验和本身之前的尾部最后一个字符
        # 使用二进制和算法，取模256
        checksum = 0

        # 计算消息内容和ETX的校验和
        message_plus_etx = astm_message + etx

        # 计算拼接后整个字符串的校验和（二进制和，取模256）
        for char in message_plus_etx:
            checksum += ord(char)
        checksum %= 256  # 取模256

        # 确保校验和是两位十六进制格式
        checksum_hex = f'{checksum:02X}'

        # 记录校验和计算结果
        self.logger.log_lis(
            f"Checksum calculation for barcode {barcode}: message+etx length={len(message_plus_etx)}, checksum={checksum_hex}")

        # 构建最终消息（按照示例格式：STX + 消息 + ETX + 校验和 + CR + LF）
        final_message = stx + astm_message + etx + checksum_hex + self.RECORD_SEP + lf

        self.logger.log_lis(f"Built query message for barcode: {barcode}")
        self.logger.log_lis(f"Query message content: {repr(final_message)}")

        return final_message

    def _get_test_name(self, test_code):
        """根据测试代码获取测试名称
        Args:
            test_code: 测试代码
        Returns:
            str: 测试名称
        """
        test_names = {
            'C3': 'C3',
            'TEST002': '生化常规',
            'TEST003': '肝功能',
            'TEST004': '肾功能'
        }
        # return test_names.get(test_code, test_code)
        return test_names.get(test_code, "未知项目")
