import { ref, computed } from 'vue'

const token = ref(localStorage.getItem('token'))
const role = ref(localStorage.getItem('role'))
const mustChangePassword = ref(localStorage.getItem('mustChangePassword') === 'true')

export const isLoggedIn = computed(() => !!token.value)
export const isRolesAdmin = computed(() => role.value === 'ROLES_ADMIN')

export function login(newToken: string, newRole: string, newMustChangePassword: boolean) {
  localStorage.setItem('token', newToken)
  localStorage.setItem('role', newRole)
  localStorage.setItem('mustChangePassword', String(newMustChangePassword))

  token.value = newToken
  role.value = newRole
  mustChangePassword.value = newMustChangePassword
}

export function completePasswordChange() {
  localStorage.setItem('mustChangePassword', 'false')
  mustChangePassword.value = false
}

export function logout() {
  localStorage.removeItem('token')
  localStorage.removeItem('role')
  localStorage.removeItem('mustChangePassword')

  token.value = null
  role.value = null
  mustChangePassword.value = false
}

export function getToken() {
  return token.value
}
