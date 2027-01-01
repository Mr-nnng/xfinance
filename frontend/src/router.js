import { createRouter, createWebHistory } from 'vue-router'
import OverviewView from './views/OverviewView.vue'
import ValuationView from './views/ValuationView.vue'
import InstrumentView from './views/InstrumentView.vue'
import CustomIndexView from './views/CustomIndexView.vue'
import ToolsView from './views/ToolsView.vue'

const routes = [
  { path: '/', name: 'overview', component: OverviewView },
  {
    path: '/valuation',
    name: 'valuation',
    component: ValuationView,
  },
  {
    path: '/s/:symbol',
    name: 'instrument',
    component: InstrumentView,
  },
  {
    path: '/i/:id',
    name: 'custom-index',
    component: CustomIndexView,
  },
  {
    path: '/tools',
    name: 'tools',
    component: ToolsView,
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

export default createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 }
  },
})
