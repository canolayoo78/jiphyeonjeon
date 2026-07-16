package com.ssafy.db.repository;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.ConferenceCategory;
import com.ssafy.db.entity.QConferenceCategory;

@Repository
public class ConferenceCategoryRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;

    private final QConferenceCategory qConferenceCategory = QConferenceCategory.conferenceCategory;

    public ConferenceCategory findCategoryById(Long categoryId) {
        return jpaQueryFactory.selectFrom(qConferenceCategory)
                .where(qConferenceCategory.id.eq(categoryId))
                .fetchOne();
    }
}
