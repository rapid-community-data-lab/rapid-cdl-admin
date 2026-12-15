<script setup lang="ts">
import { ElMessage } from "element-plus";
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { completePasswordChange, logout as clearAuth } from "@/auth";

const apiBase = import.meta.env.VITE_ADMIN_API_BASE_URL;
const router = useRouter();
const email = ref("");
const newPassword = ref("");
const confirmPassword = ref("");
const isLoading = ref(false);
const isSaving = ref(false);

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function responseMessage(response: Response): Promise<string> {
  const data = await response.json().catch(() => ({}));
  return data.message || "The request could not be completed.";
}

async function loadAccount() {
  isLoading.value = true;
  try {
    const response = await fetch(`${apiBase}/me`, {
      headers: authHeaders()
    });

    if (response.status === 401) {
      clearAuth();
      await router.push("/login");
      return;
    }

    if (!response.ok) {
      throw new Error(await responseMessage(response));
    }

    const data = await response.json();
    email.value = data.email;
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "Unable to load account.");
  } finally {
    isLoading.value = false;
  }
}

async function resetPassword() {
  if (newPassword.value !== confirmPassword.value) {
    ElMessage.error("The new passwords do not match.");
    return;
  }

  isSaving.value = true;
  try {
    const response = await fetch(`${apiBase}/me/password`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        ...authHeaders()
      },
      body: JSON.stringify({
        newPassword: newPassword.value,
        confirmPassword: confirmPassword.value
      })
    });

    if (response.status === 401) {
      clearAuth();
      await router.push("/login");
      return;
    }

    if (!response.ok) {
      throw new Error(await responseMessage(response));
    }

    newPassword.value = "";
    confirmPassword.value = "";
    completePasswordChange();
    ElMessage.success("Password reset successfully.");
    await router.push("/");
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : "Unable to reset password.");
  } finally {
    isSaving.value = false;
  }
}

onMounted(loadAccount);
</script>

<template>
  <el-card class="auth-card reset-password-card">
    <h2>Reset password</h2>
    <el-form label-position="top" @submit.prevent="resetPassword">
      <el-form-item label="Account">
        <el-input v-model="email" readonly :loading="isLoading" />
      </el-form-item>
      <el-form-item label="New password">
        <el-input v-model="newPassword" type="password" show-password autocomplete="new-password" />
      </el-form-item>
      <el-form-item label="Confirm new password">
        <el-input
          v-model="confirmPassword"
          type="password"
          show-password
          autocomplete="new-password"
        />
      </el-form-item>
      <el-button type="primary" :loading="isSaving" :disabled="isSaving" @click="resetPassword">
        Save password
      </el-button>
    </el-form>
  </el-card>
</template>

<style scoped>
.reset-password-card {
  max-width: 480px;
}

.reset-password-card h2 {
  margin-top: 0;
}

.reset-password-card .el-button {
  width: 100%;
}
</style>
