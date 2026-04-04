<template>
  <el-row justify="center" align="middle" style="height: 100vh; background: #f3f4f6">
    <el-col :span="8">
      <el-card>
        <template #header>登录系统</template>
        <el-form :model="form" @submit.prevent="onSubmit">
          <el-form-item label="账号">
            <el-input v-model="form.username" placeholder="请输入账号" />
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="form.password" type="password" placeholder="请输入密码" show-password />
          </el-form-item>
          <el-button type="primary" style="width: 100%" :loading="loading" @click="onSubmit">登录</el-button>
        </el-form>
      </el-card>
    </el-col>
  </el-row>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'

import { login } from '../api/auth'

const router = useRouter()
const loading = ref(false)
const form = reactive({
  username: 'admin',
  password: 'admin123',
})

async function onSubmit() {
  if (!form.username || !form.password) {
    ElMessage.warning('请输入账号和密码')
    return
  }
  loading.value = true
  try {
    const { data } = await login(form)
    localStorage.setItem('cb_token', data.access_token)
    localStorage.setItem('cb_user', data.username)
    localStorage.setItem('cb_role', data.role)
    ElMessage.success('登录成功')
    router.push('/product')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>
