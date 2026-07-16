<template>
  <div class="card">
    <div class="image-wrapper">
      <img v-if="thumbnailUrl" :src="thumbnailUrl" alt="" class="thumbnail-image" />
    </div>
    <div class="card-content">
      <span class="title">{{ title }}</span>
      <div class="bottom">
        <span>{{ desc }}</span>
      </div>
      <div class="meta">
        <span>{{ participantCount }}명 참여</span>
        <span>{{ isActive ? '진행중' : '종료' }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.card {
  height: 100%;
  border: 1px solid #ddd;
  border-radius: 8px;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
  overflow: hidden;
  background-color: white;
}

.image-wrapper {
  width: 100%;
  height: 190px;
  background-image: url('../../../assets/images/placeholder.png');
  background-size: cover;
  background-position: center;
}

.thumbnail-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.card-content {
  text-align: left;
  padding: 14px;
}

.title {
  display: block;
  font-weight: bold;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bottom {
  margin-top: 5px;
  display: -webkit-box;
  word-wrap: break-word;
  -webkit-box-orient: vertical;
  overflow: hidden;
  text-overflow: ellipsis;
}

.meta {
  display: flex;
  justify-content: space-between;
  margin-top: 12px;
  font-size: 12px;
  color: #6b7280;
}

@media (max-width: 1269px) {
  .bottom {
    -webkit-line-clamp: 2;
    height: 42px;
  }
}

@media (min-width: 1270px) {
  .bottom {
    -webkit-line-clamp: 3;
    height: 60px;
  }
}
</style>

<script>
export default {
  name: 'ConferenceCard',

  props: {
    title: {
      type: String,
      default: '제목'
    },
    desc: {
      type: String,
      default: '설명이 없습니다.'
    },
    thumbnailUrl: {
      type: String,
      default: ''
    },
    participantCount: {
      type: Number,
      default: 0
    },
    isActive: {
      type: Boolean,
      default: false
    }
  }
}
</script>
