#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AtellicaSimulator 异常层次结构

提供按模块分类的自定义异常，便于精准捕获和处理错误。
"""


class AtellicaError(Exception):
    """项目基异常类"""
    pass


# ==================== 数据库相关 ====================

class DatabaseError(AtellicaError):
    """数据库操作错误"""
    pass


class DatabaseInitError(DatabaseError):
    """数据库初始化失败"""
    pass


# ==================== 协议相关 ====================

class ProtocolError(AtellicaError):
    """通信协议错误基类"""
    pass


class MessageParseError(ProtocolError):
    """消息解析失败"""
    pass


class ChecksumError(ProtocolError):
    """校验和验证失败"""
    pass


class HandshakeError(ProtocolError):
    """握手流程错误"""
    pass


# ==================== 连接相关 ====================

class CommunicationError(AtellicaError):
    """通信错误基类"""
    pass


class ConnectionTimeoutError(CommunicationError):
    """连接超时"""
    pass


class KeepAliveTimeoutError(CommunicationError):
    """Keep-Alive超时"""
    pass
