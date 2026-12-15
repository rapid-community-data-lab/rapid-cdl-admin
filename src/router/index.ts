import { createRouter, createWebHistory } from 'vue-router'
import IndexPage from '@/views/IndexPage.vue'
import ManageAdminPage from '@/views/CreateAdminPage.vue'
import LoginPage from "@/views/LoginPage.vue";
import ResetPasswordPage from "@/views/ResetPasswordPage.vue";

const routes = [
  {
    path: '/',
    name: 'index',
    component: IndexPage,
    meta: {
      requiresAuth: true,
    },
  },
  {
    path: '/ingest',
    name: 'ingest',
    component: () => import('@/views/IngestPage.vue'),
    meta: {
      requiresAuth: true,
    },
  },
  {
    path: "/manage-admin",
    name: "manage-admin",
    component: ManageAdminPage,
    meta: {
      requiresAuth: true,
      requiresRolesAdmin: true,
    },
  },
  {
    path: "/login",
    name: "login",
    component: LoginPage,
  },
  {
    path: "/reset-password",
    name: "reset-password",
    component: ResetPasswordPage,
    meta: {
      requiresAuth: true,
    },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  const mustChangePassword = localStorage.getItem('mustChangePassword') === 'true'
  if (to.meta.requiresAuth && !token) {
    return '/login'
  }
  if (token && mustChangePassword && to.name !== 'reset-password') {
    return '/reset-password'
  }
  if (to.name === 'login' && token) {
    return '/'
  }
  if (to.meta.requiresRolesAdmin) {
    const role = localStorage.getItem('role')

    if (role !== 'ROLES_ADMIN') {
      return '/'
    }
  }
  return true
})

export default router
