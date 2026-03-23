#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库 Repository 层 - 封装所有 SQLite 数据库操作

将数据库访问逻辑从 AtellicaCore 中分离，提供清晰的持久化接口。
每个方法内创建独立连接并关闭，保持线程安全。
"""

import os
import time
import sqlite3

from exceptions import DatabaseError, DatabaseInitError


class SampleRepository:
    """样本数据库仓库 - 管理 on_board_samples 和 locked_carrier_info 表"""

    def __init__(self, db_dir, logger):
        """初始化仓库并创建数据库表

        Args:
            db_dir: 数据库文件所在目录
            logger: 日志记录器
        """
        self.db_dir = db_dir
        self.logger = logger
        self._init_database()

    def _get_connection(self):
        """获取数据库连接

        Returns:
            sqlite3.Connection: 数据库连接对象
        """
        db_path = os.path.join(self.db_dir, 'atellica.db')
        return sqlite3.connect(db_path)

    def _init_database(self):
        """初始化 SQLite 数据库，创建所需表

        Raises:
            DatabaseInitError: 数据库初始化失败时抛出
        """
        conn = None
        try:
            if not os.path.exists(self.db_dir):
                os.makedirs(self.db_dir)

            conn = self._get_connection()
            cursor = conn.cursor()

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS on_board_samples (
                    sample_id TEXT PRIMARY KEY,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    load_time DATETIME NOT NULL
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS locked_carrier_info (
                    interface_positions TEXT PRIMARY KEY,
                    sample_id TEXT,
                    carrier_occupancy INTEGER
                )
            ''')

            conn.commit()

            db_path = os.path.join(self.db_dir, 'atellica.db')
            self.logger.info(f"Database initialized successfully at {db_path}")

        except sqlite3.Error as e:
            self.logger.error(f"Error initializing database: {str(e)}")
            raise DatabaseInitError(f"Database initialization failed: {e}") from e
        except Exception as e:
            self.logger.error(f"Unexpected error initializing database: {str(e)}")
            raise DatabaseInitError(f"Database initialization failed: {e}") from e
        finally:
            if conn:
                conn.close()

    def load_all_samples(self):
        """从数据库加载所有在线样本

        Returns:
            list[tuple]: [(sample_id, load_time), ...] 样本记录列表
        """
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT sample_id, load_time FROM on_board_samples")
            records = cursor.fetchall()
            return records or []
        except sqlite3.Error as e:
            self.logger.error(f"Error loading samples from database: {str(e)}")
            return []
        except Exception as e:
            self.logger.error(f"Unexpected error loading samples: {str(e)}")
            return []
        finally:
            if conn:
                conn.close()

    def load_locked_carriers(self):
        """从数据库加载锁定的载体信息

        Returns:
            list[str]: 锁定的接口位置索引列表，如 [0, 1]
        """
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT interface_positions FROM locked_carrier_info")
            locked_records = cursor.fetchall()

            locked_positions = []
            for record in locked_records:
                try:
                    position_str = record[0]
                    if position_str.startswith('IP'):
                        position_idx = int(position_str[2:])
                        locked_positions.append(position_idx)
                except (ValueError, IndexError) as e:
                    self.logger.warning(f"解析接口位置失败: {e}")

            return locked_positions
        except sqlite3.Error as e:
            self.logger.error(f"Error loading locked carriers: {str(e)}")
            return []
        except Exception as e:
            self.logger.error(f"Unexpected error loading locked carriers: {str(e)}")
            return []
        finally:
            if conn:
                conn.close()

    def insert_sample(self, sample_id, load_time):
        """将样本插入数据库

        Args:
            sample_id: 样本ID
            load_time: 装载时间（时间戳）
        """
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()

            load_time_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(load_time))

            cursor.execute('''
                INSERT OR REPLACE INTO on_board_samples 
                (sample_id, load_time)
                VALUES (?, ?)
            ''', (sample_id, load_time_str))

            conn.commit()

            self.logger.info(f"Inserted sample {sample_id} into database")

        except sqlite3.Error as e:
            self.logger.error(f"Error inserting sample {sample_id} into database: {str(e)}")
        except Exception as e:
            self.logger.error(f"Unexpected error inserting sample {sample_id} into database: {str(e)}")
        finally:
            if conn:
                conn.close()

    def delete_sample(self, sample_id):
        """从数据库中删除样本

        Args:
            sample_id: 样本ID
        """
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()

            cursor.execute('''
                DELETE FROM on_board_samples WHERE sample_id = ?
            ''', (sample_id,))

            if cursor.rowcount > 0:
                self.logger.info(f"Deleted sample {sample_id} from database")

            conn.commit()

        except sqlite3.Error as e:
            self.logger.error(f"Error deleting sample {sample_id} from database: {str(e)}")
        except Exception as e:
            self.logger.error(f"Unexpected error deleting sample {sample_id} from database: {str(e)}")
        finally:
            if conn:
                conn.close()

    def save_locked_carrier(self, interface_positions, sample_id, carrier_occupancy):
        """持久化存储锁定状态到数据库

        Args:
            interface_positions: 接口位置，格式为 "IP0" / "IP1"
            sample_id: 样本ID
            carrier_occupancy: carrier 状态
        """
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()

            cursor.execute(
                'SELECT interface_positions FROM locked_carrier_info WHERE interface_positions = ?',
                (interface_positions,)
            )
            existing_record = cursor.fetchone()

            if existing_record:
                cursor.execute('''
                    UPDATE locked_carrier_info 
                    SET sample_id = ?, carrier_occupancy = ? 
                    WHERE interface_positions = ?
                ''', (sample_id, carrier_occupancy, interface_positions))
            else:
                cursor.execute('''
                    INSERT INTO locked_carrier_info (interface_positions, sample_id, carrier_occupancy)
                    VALUES (?, ?, ?)
                ''', (interface_positions, sample_id, carrier_occupancy))

            conn.commit()
        except sqlite3.Error as e:
            self.logger.error(f"Error saving locked carrier to database: {str(e)}")
        except Exception as e:
            self.logger.error(f"Unexpected error saving locked carrier to database: {str(e)}")
        finally:
            if conn:
                conn.close()

    def delete_locked_carrier(self, interface_positions):
        """从数据库中删除锁定状态记录

        Args:
            interface_positions: 接口位置，格式为 "IP0" / "IP1"
        """
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()

            cursor.execute(
                'DELETE FROM locked_carrier_info WHERE interface_positions = ?',
                (interface_positions,)
            )
            conn.commit()
        except sqlite3.Error as e:
            self.logger.error(f"Error deleting locked carrier from database: {str(e)}")
        except Exception as e:
            self.logger.error(f"Unexpected error deleting locked carrier from database: {str(e)}")
        finally:
            if conn:
                conn.close()
